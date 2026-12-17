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
let queue: any[] = [];
let processing = false;
let paused = false;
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

/**
 * Atomic download: fetch into a temporary ".part" file, verify it is complete,
 * and only then replace the previous copy. If anything fails, the old copy is
 * left untouched and no half-written file is activated.
 */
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
  // Only now (fully downloaded + verified) swap in the new copy.
  try {
    if (finalFile.exists) finalFile.delete();
  } catch {}
  await tmpFile.move(finalFile);
  manifest[video.id] = {
    signature: signatureOf(video),
    size: finalFile.size || 0,
    cachedAt: Date.now(),
  };
  await saveManifest();
}

/** True if the video is missing locally or its content signature changed. */
function needsDownload(video: any): boolean {
  if (!video || !video.id) return false;
  const entry = manifest[video.id];
  if (!entry || entry.signature !== signatureOf(video)) return true;
  try {
    const file = new File(getDir(), `${video.id}.mp4`);
    return !file.exists || file.size < 1000;
  } catch {
    return true;
  }
}

/** Add videos to the background download queue (no duplicates) and start it. */
function enqueue(videos: any[], priority = false): void {
  let added = 0;
  for (const v of videos) {
    if (!v || !v.id) continue;
    if (downloadingId === v.id) continue;
    if (queue.find((q) => q.id === v.id)) continue;
    if (priority) {
      queue.unshift(v);
    } else {
      queue.push(v);
    }
    added += 1;
  }
  if (added > 0) {
    syncTotal += added;
    emit();
    // Fire-and-forget: never blocks navigation or playback.
    processQueue();
  }
}

/** Process the download queue one item at a time, in the background. */
async function processQueue(): Promise<void> {
  if (processing || paused) return;
  processing = true;
  syncing = true;
  emit();
  try {
    while (queue.length > 0 && !paused) {
      const video = queue.shift();
      if (!needsDownload(video)) {
        syncDone += 1;
        emit();
        continue;
      }
      downloadingId = video.id;
      emit();
      try {
        await downloadToCache(video);
      } catch {
        // Keep going; streaming remains available as a fallback.
      }
      downloadingId = null;
      syncDone += 1;
      emit();
    }
  } finally {
    processing = false;
    syncing = false;
    downloadingId = null;
    syncDone = 0;
    syncTotal = 0;
    emit();
  }
}

/**
 * Pause background downloads (e.g. while a video player is open) so they never
 * compete for bandwidth with the video the student is actually watching. The
 * current in-flight download finishes, then the queue waits until resumed.
 */
export function pauseQueue(): void {
  paused = true;
}

/** Resume background downloads previously paused by pauseQueue(). */
export function resumeQueue(): void {
  if (!paused) return;
  paused = false;
  if (queue.length > 0 && !processing) {
    syncTotal += queue.length;
    emit();
    processQueue();
  }
}

/**
 * Bring the local cache up to date by downloading new/changed videos in the
 * background. Never deletes existing local copies (manual "clear all" only),
 * so a slow start or a flaky network can never wipe saved videos.
 */
export async function syncWithServer(): Promise<void> {
  if (isWeb) return;
  await ensureLoaded();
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

    enqueue(wanted.filter(needsDownload));
  } catch {
    // Ignore: nothing is deleted, cache stays as-is until next successful sync.
  }
}

/**
 * Ensure a single video gets saved in the background (e.g. when the student
 * opens it directly). Streaming plays immediately while this downloads.
 */
export async function ensureCached(video: any): Promise<void> {
  if (isWeb || !video || !video.id) return;
  await ensureLoaded();
  if (!needsDownload(video)) return;
  // Priority: this is the video the student just opened, so cache it first.
  enqueue([video], true);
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
  queue = [];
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
  ensureCached,
  pauseQueue,
  resumeQueue,
  getCacheSize,
  clearAll,
  formatBytes,
};
