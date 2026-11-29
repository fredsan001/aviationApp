// Offline airport packs for the ATC Trainer: FAA charts + scenario texts saved on the phone.
import { Platform } from 'react-native';
import * as FileSystem from 'expo-file-system/legacy';
import { apiService, API_URL } from './api';

const ROOT = `${FileSystem.documentDirectory || ''}atc_packs/`;
const isWeb = Platform.OS === 'web';

export interface PackChart { name: string; file: string; kind: string; label: string; url: string; bytes: number; bounds?: any; min_zoom?: number; max_zoom?: number; approx?: boolean }
export interface PackManifest { icao: string; version: string; charts: PackChart[]; scenarios: any[]; total_bytes: number; saved_bytes?: number }

const dir = (icao: string) => `${ROOT}${icao}/`;
const manifestPath = (icao: string) => `${dir(icao)}manifest.json`;

export const packSupported = !isWeb;

export async function getPack(icao: string): Promise<PackManifest | null> {
  if (isWeb) return null;
  try {
    const info = await FileSystem.getInfoAsync(manifestPath(icao));
    if (!info.exists) return null;
    return JSON.parse(await FileSystem.readAsStringAsync(manifestPath(icao)));
  } catch { return null; }
}

export async function downloadPack(icao: string, onProgress: (f: number) => void): Promise<PackManifest> {
  const m: PackManifest = await apiService.atcTrainerAirportPack(icao);
  if (isWeb) return m;
  await FileSystem.makeDirectoryAsync(dir(icao), { intermediates: true }).catch(() => {});
  const total = Math.max(1, m.total_bytes);
  let done = 0;
  for (const c of m.charts) {
    const target = `${dir(icao)}${c.file}`;
    const info = await FileSystem.getInfoAsync(target);
    if (!info.exists) {
      // Download to a temp file and rename only when complete, so an interrupted download never looks finished
      const tmp = `${target}.part`;
      await FileSystem.deleteAsync(tmp, { idempotent: true });
      const dl = FileSystem.createDownloadResumable(`${API_URL}${c.url}`, tmp, {}, (p) => {
        onProgress(Math.min(0.99, (done + p.totalBytesWritten) / total));
      });
      const res = await dl.downloadAsync();
      if (!res || res.status !== 200) {
        await FileSystem.deleteAsync(tmp, { idempotent: true });
        throw new Error(`download failed ${c.file}`);
      }
      await FileSystem.moveAsync({ from: tmp, to: target });
    }
    done += c.bytes;
    onProgress(Math.min(0.99, done / total));
  }
  m.saved_bytes = m.total_bytes;
  await FileSystem.writeAsStringAsync(manifestPath(icao), JSON.stringify(m));
  onProgress(1);
  return m;
}

export async function deletePack(icao: string) {
  if (isWeb) return;
  await FileSystem.deleteAsync(dir(icao), { idempotent: true });
}

/** Local file URI when the airport pack is saved, otherwise the backend URL. */
export function chartUri(icao: string, c: { file: string; url: string }, saved: boolean) {
  return saved && !isWeb ? `${dir(icao)}${c.file}` : `${API_URL}${c.url}`;
}

export function savedScenario(pack: PackManifest | null, scenarioId: string) {
  return pack?.scenarios?.find((s) => s.id === scenarioId) || null;
}

export const fmtMB = (b: number) => `${(b / 1048576).toFixed(1)} MB`;
