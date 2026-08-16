"""Analyze spectral profile of all ATC videos to calibrate the radio effect."""
import os, sys, wave, subprocess, tempfile
import numpy as np
import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
UPLOADS = '/app/backend/uploads'

def extract_wav(mp4_path):
    out = tempfile.mktemp(suffix='.wav')
    subprocess.run([FFMPEG, '-v', 'error', '-i', mp4_path, '-ac', '1', '-ar', '44100',
                    '-acodec', 'pcm_s16le', '-y', out], check=True, capture_output=True)
    with wave.open(out, 'rb') as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
        sr = w.getframerate()
    os.remove(out)
    return data, sr

def band_energy(data, sr):
    n = len(data)
    spec = np.abs(np.fft.rfft(data * np.hanning(n)))**2
    freqs = np.fft.rfftfreq(n, 1/sr)
    bands = [(0,150),(150,300),(300,500),(500,800),(800,1200),(1200,1800),(1800,2500),(2500,3500),(3500,5000),(5000,8000),(8000,22050)]
    total = spec.sum()
    result = {}
    for lo, hi in bands:
        mask = (freqs >= lo) & (freqs < hi)
        e = spec[mask].sum() / total
        result[f'{lo}-{hi}'] = 10*np.log10(e + 1e-12)
    return result

def analyze(path):
    data, sr = extract_wav(path)
    # frame-based RMS to find speech vs quiet
    frame = int(sr * 0.05)
    nframes = len(data) // frame
    sq = data[:nframes*frame].reshape(nframes, frame)**2
    rms = np.sqrt(sq.mean(axis=1))
    rms_db = 20*np.log10(rms + 1e-9)
    speech_thresh = np.percentile(rms_db, 75)
    quiet_thresh = np.percentile(rms_db, 25)
    speech_rms = np.mean(rms_db[rms_db >= speech_thresh])
    quiet_rms = np.mean(rms_db[rms_db <= quiet_thresh])
    peak = 20*np.log10(np.max(np.abs(data)) + 1e-9)
    overall = 20*np.log10(np.sqrt(np.mean(data**2)) + 1e-9)
    crest = peak - overall
    # spectral bands on speech-heavy section (loudest contiguous 10s)
    win = int(sr * 10)
    if len(data) > win:
        cs = np.cumsum(data**2)
        energies = cs[win:] - cs[:-win]
        start = int(np.argmax(energies[::frame])) * frame
        seg = data[start:start+win]
    else:
        seg = data
    bands = band_energy(seg, sr)
    return dict(speech_rms=speech_rms, quiet_rms=quiet_rms, snr=speech_rms-quiet_rms,
                peak=peak, overall=overall, crest=crest, bands=bands)

if __name__ == '__main__':
    files = [f for f in os.listdir(UPLOADS) if f.endswith('.mp4')]
    all_bands = {}
    for f in sorted(files):
        r = analyze(os.path.join(UPLOADS, f))
        print(f"\n=== {f} ===")
        print(f"  speech RMS: {r['speech_rms']:.1f} dBFS | quiet RMS: {r['quiet_rms']:.1f} dBFS | SNR: {r['snr']:.1f} dB")
        print(f"  peak: {r['peak']:.1f} | overall: {r['overall']:.1f} | crest: {r['crest']:.1f} dB")
        for b, v in r['bands'].items():
            print(f"    {b:>12} Hz: {v:6.1f} dB")
            all_bands.setdefault(b, []).append(v)
    print("\n=== AVERAGE BAND PROFILE (relative dB) ===")
    for b, vals in all_bands.items():
        print(f"  {b:>12} Hz: {np.mean(vals):6.1f} dB  (range {min(vals):.1f} to {max(vals):.1f})")
