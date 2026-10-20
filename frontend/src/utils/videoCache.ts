import { Platform } from 'react-native';
import { File, Directory, Paths } from 'expo-file-system';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiService } from './api';

const isWeb = Platform.OS === 'web';
const DIR_NAME = 'aeroenglish_videos';
const MANIFEST_KEY = 'video_cache_manifest_v1';

interface ManifestEntry {
  signature: string;
  size: number;
  cachedAt: number;
}

type Manifest = Record<string, ManifestEntry>;

export interface CacheStatus {
  syncing: boolean;
  downloadingId: string | null;
  cachedIds: string[];
  done: number;
  total: number;
}

type Listener = (status: CacheStatus) => void;

let manifest: Manifest = {};
let loaded = false;
let syncing = false;
let downloadingId: string | null = null;
let syncDone = 0;
let syncTotal = 0;
const listeners = new Set<Listener>();

function currentStatus(): CacheStatus {
  return {
    syncing,
    downloadingId,
    cachedIds: Object.keys(manifest),
    done: syncDone,
    total: syncTotal,
  };
}

function emit() {
  const status = currentStatus();
  listeners.forEach((l) => {
    try {
      l(status);
    } catch {
      // ignore listener errors
    }
  });
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  listener(currentStatus());
  return () => {
    listeners.delete(listener);
  };
}

function getDir(): Directory {
  const dir = new Directory(Paths.document, DIR_NAME);
  if (!dir.exists) {
    dir.create({ intermediates: true, idempotent: true });
  }
  return dir;
}

function signatureOf(video: any): string {
  return `${video.id}|${video.created_at || ''}|${video.duration || 0}`;
}

async function ensureLoaded(): Promise<void> {
  if (loaded) return;
  try {
    const raw = await AsyncStorage.getItem(MANIFEST_KEY);
    manifest = raw ? JSON.parse(raw) : {};
  } catch {
    manifest = {};
  }
  loaded = true;
}

async function saveManifest(): Promise<void> {
  try {
    await AsyncStorage.setItem(MANIFEST_KEY, JSON.stringify(manifest));
  } catch {
    // ignore
  }
}

/** Returns a local file:// uri if the video is cached and present on disk, else null. */
export async function getLocalUri(videoId: string): Promise<string | null> {
  if (isWeb) return null;
  await ensureLoaded();
  if (!manifest[videoId]) return null;
  try {
    const file = new File(getDir(), `${videoId}.mp4`);
    if (file.exists && file.size > 1000) {
      return file.uri;
    }
  } catch {
    // ignore
  }
  return null;
}

export async function isCached(videoId: string): Promise<boolean> {
  return (await getLocalUri(videoId)) !== null;
}

async function downloadToCache(video: any): Promise<void> {
  const dir = getDir();
  const finalFile = new File(dir, `${video.id}.mp4`);
  const tmpFile = new File(dir, `${video.id}.part`);
  try {
    if (tmpFile.exists) tmpFile.delete();
  } catch {}
  const url = apiService.getVideoStreamUrl(video.id);
  await File.downloadFileAsync(url, tmpFile, { idempotent: true });
  if (!tmpFile.exists || tmpFile.size < 1000) {
    try {
      if (tmpFile.exists) tmpFile.delete();
    } catch {}
    throw new Error('Download incomplete');
  }
  try {
    if (finalFile.exists) finalFile.delete();
  } catch {}
  tmpFile.move(finalFile);
  manifest[video.id] = {
    signature: signatureOf(video),
    size: finalFile.size || 0,
    cachedAt: Date.now(),
  };
  await saveManifest();
}

function removeFromDisk(videoId: string) {
  try {
    const file = new File(getDir(), `${videoId}.mp4`);
    if (file.exists) file.delete();
  } catch {}
  try {
    const part = new File(getDir(), `${videoId}.part`);
    if (part.exists) part.delete();
  } catch {}
}

/**
 * Compare cached videos with the server and bring the local copy up to date:
 * delete removed videos, download new/changed ones (one at a time).
 */
export async function syncWithServer(): Promise<void> {
  if (isWeb || syncing) return;
  await ensureLoaded();

  syncing = true;
  downloadingId = null;
  syncDone = 0;
  syncTotal = 0;
  emit();

  try {
    const [videosRaw, introRes] = await Promise.all([
      apiService.getVideos().catch(() => []),
      apiService.getIntroVideo().catch(() => ({ video: null })),
    ]);

    const wanted: any[] = (videosRaw || []).filter(
      (v: any) => v && v.id && !v.is_processing && v.is_published !== false
    );
    if (introRes && introRes.video && !wanted.find((v) => v.id === introRes.video.id)) {
      wanted.push(introRes.video);
    }

    const wantedIds = new Set(wanted.map((v) => v.id));

    // Remove videos that no longer exist on the server
    for (const id of Object.keys(manifest)) {
      if (!wantedIds.has(id)) {
        removeFromDisk(id);
        delete manifest[id];
      }
    }
    await saveManifest();
    emit();

    // Download missing or changed videos sequentially
    const toDownload = wanted.filter((v) => {
      const entry = manifest[v.id];
      if (!entry || entry.signature !== signatureOf(v)) return true;
      try {
        const file = new File(getDir(), `${v.id}.mp4`);
        return !file.exists || file.size < 1000;
      } catch {
        return true;
      }
    });

    syncTotal = toDownload.length;
    emit();

    for (const video of toDownload) {
      downloadingId = video.id;
      emit();
      try {
        await downloadToCache(video);
      } catch {
        // keep going; streaming remains available as fallback
      }
      syncDone += 1;
      downloadingId = null;
      emit();
    }
  } finally {
    syncing = false;
    downloadingId = null;
    emit();
  }
}

export async function getCacheSize(): Promise<number> {
  if (isWeb) return 0;
  await ensureLoaded();
  let total = 0;
  try {
    const dir = getDir();
    for (const entry of dir.list()) {
      if (entry instanceof File) {
        total += entry.size || 0;
      }
    }
  } catch {
    // fall back to manifest sizes
    total = Object.values(manifest).reduce((s, e) => s + (e.size || 0), 0);
  }
  return total;
}

export async function clearAll(): Promise<void> {
  if (isWeb) return;
  await ensureLoaded();
  try {
    const dir = getDir();
    if (dir.exists) dir.delete();
  } catch {}
  manifest = {};
  await saveManifest();
  emit();
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 MB';
  const mb = bytes / (1024 * 1024);
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`;
  return `${mb.toFixed(1)} MB`;
}

export const videoCache = {
  subscribe,
  getLocalUri,
  isCached,
  syncWithServer,
  getCacheSize,
  clearAll,
  formatBytes,
};
