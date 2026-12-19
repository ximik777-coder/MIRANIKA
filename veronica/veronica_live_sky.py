#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ВЕРОНИКА (SUPER-EYE) v2.2 — Панорама Вселенной и Детектор Созвездий в прямом режиме
Том 3 («Гранит и Янтарь»)
"""
import datetime
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import maximum_filter
import scipy.io.wavfile as wav

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from izhikevich_spiking import IzhikevichSpikingLayer
from miranika_studio_bridge import MIX_MASTER

WHITELIST_HOSTS = {
    "sdo.gsfc.nasa.gov",
    "soho.nascom.nasa.gov",
    "epic.gsfc.nasa.gov",
    "services.swpc.noaa.gov",
    "www.cfht.hawaii.edu",
    "images-api.nasa.gov",
    "images-assets.nasa.gov",
}

OUT_DIR = Path(__file__).resolve().parent / "live_observations"
MEM_DIR = BASE_DIR / "miranika_memory"
USER_AGENT = "MIRANIKA-Veronica-SuperEye/2.2 (OpenScience; DOI:10.5281/zenodo.25409099)"

CONSTELLATION_CATALOG = [
    {"name": "Cassiopeia (Кассиопея)", "ra_h": 1.0, "dec_deg": 60.0, "query": "Cassiopeia A supernova remnant"},
    {"name": "Andromeda (Андромеда)", "ra_h": 0.71, "dec_deg": 41.2, "query": "Andromeda Galaxy M31"},
    {"name": "Perseus (Персей)", "ra_h": 3.4, "dec_deg": 45.0, "query": "Perseus cluster galaxy"},
    {"name": "Taurus & Pleiades (Телец и Плеяды)", "ra_h": 3.78, "dec_deg": 24.1, "query": "Pleiades M45 star cluster"},
    {"name": "Auriga (Возничий)", "ra_h": 5.3, "dec_deg": 42.0, "query": "Flaming Star Nebula IC 405"},
    {"name": "Orion (Орион)", "ra_h": 5.58, "dec_deg": -5.4, "query": "Orion Nebula M42"},
    {"name": "Gemini (Близнецы)", "ra_h": 7.1, "dec_deg": 22.0, "query": "Eskimo Nebula NGC 2392"},
    {"name": "Ursa Major (Большая Медведица)", "ra_h": 11.3, "dec_deg": 55.0, "query": "Whirlpool Galaxy M51"},
    {"name": "Lyra & Vega (Лира)", "ra_h": 18.8, "dec_deg": 36.0, "query": "Ring Nebula M57"},
    {"name": "Cygnus (Лебедь)", "ra_h": 20.6, "dec_deg": 42.0, "query": "Cygnus X-1 Veil Nebula"},
    {"name": "Pegasus (Пегас)", "ra_h": 22.7, "dec_deg": 20.0, "query": "Stephan Quintet Pegasus"},
]


def safe_fetch_bytes(url: str, timeout: int = 25, max_bytes: int = 18_000_000) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in WHITELIST_HOSTS:
        raise ValueError(f"Заблокировано Layer-1 Immune Shield: домен {parsed.hostname} вне белого списка!")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("Превышен безопасный лимит размера кадра (18 МБ)")
        return data


def compute_visible_constellations(lat_deg: float = 56.40, lon_deg: float = 38.71) -> dict:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    y, m = now_utc.year, now_utc.month
    d = now_utc.day + (now_utc.hour + now_utc.minute / 60.0 + now_utc.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + (a // 4)
    jd = int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5
    t_ut = (jd - 2451545.0) / 36525.0
    gmst_deg = (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t_ut * t_ut) % 360.0
    lst_hours = ((gmst_deg + lon_deg) % 360.0) / 15.0

    visible = []
    for c in CONSTELLATION_CATALOG:
        ha_hours = ((lst_hours - c["ra_h"] + 12.0) % 24.0) - 12.0
        ha_rad = math.radians(ha_hours * 15.0)
        lat_rad = math.radians(lat_deg)
        dec_rad = math.radians(c["dec_deg"])
        sin_alt = math.sin(lat_rad) * math.sin(dec_rad) + math.cos(lat_rad) * math.cos(dec_rad) * math.cos(ha_rad)
        alt_deg = math.degrees(math.asin(max(-1.0, min(1.0, sin_alt))))
        if alt_deg > 15.0:
            visible.append({**c, "altitude_deg": round(alt_deg, 1), "hour_angle_h": round(ha_hours, 2)})

    visible.sort(key=lambda x: x["altitude_deg"], reverse=True)
    return {
        "utc_time": now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "observer_coords": f"{lat_deg}N, {lon_deg}E (Alexandrov/Moscow)",
        "lst_hours": round(lst_hours, 3),
        "zenith_constellations": visible[:5],
    }
def asinh_stretch(img_float: np.ndarray, alpha: float = 8.0) -> np.ndarray:
    x = np.clip(img_float, 0.0, 1.0)
    return np.arcsinh(alpha * x) / np.arcsinh(alpha)


def analyze_and_detect_stars(img_path: Path, alpha: float = 6.0, detect_stars: bool = False) -> dict:
    im = Image.open(img_path).convert("RGB").resize((512, 512), Image.Resampling.BILINEAR)
    srgb = np.asarray(im, dtype=np.float32) / 255.0
    linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    stretched = asinh_stretch(linear, alpha=alpha)

    out_png = img_path.with_name(img_path.stem + "_asinh.png")
    vis_im = Image.fromarray(np.clip(stretched * 255.0, 0, 255).astype(np.uint8))

    lum = 0.2126 * stretched[:, :, 0] + 0.7152 * stretched[:, :, 1] + 0.0722 * stretched[:, :, 2]
    fft2 = np.fft.fftshift(np.fft.fft2(lum - np.mean(lum)))
    psd = np.abs(fft2) ** 2
    y, x = np.ogrid[:512, :512]
    r = np.sqrt((x - 256) ** 2 + (y - 256) ** 2)
    hf_lf = float(np.mean(psd[(r >= 24) & (r < 128)])) / max(1e-8, float(np.mean(psd[(r >= 2) & (r < 24)])))

    stars_found = 0
    if detect_stars:
        local_max = (lum == maximum_filter(lum, size=11)) & (lum > (np.mean(lum) + 2.2 * np.std(lum)))
        ys, xs = np.where(local_max)
        mask = ((xs - 256) ** 2 + (ys - 256) ** 2) < (220 ** 2)
        xs, ys = xs[mask], ys[mask]
        intensities = lum[ys, xs]
        order = np.argsort(intensities)[::-1][:24]
        xs, ys = xs[order], ys[order]
        stars_found = len(xs)

        draw = ImageDraw.Draw(vis_im)
        pts = list(zip(xs.tolist(), ys.tolist()))
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dist = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
                if 22.0 <= dist <= 95.0:
                    draw.line([pts[i], pts[j]], fill=(229, 152, 56), width=1)
        for idx, (px, py) in enumerate(pts):
            rad = 5 if idx < 6 else 3
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], outline=(80, 220, 255), width=1)

    vis_im.save(out_png)
    return {
        "mean_luminance": round(float(np.mean(lum)), 4),
        "hf_lf_ratio": round(hf_lf, 5),
        "detected_star_nodes": stars_found,
        "manifested_image": str(out_png),
    }


def fetch_universe_panorama() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    sky_ephem = compute_visible_constellations(lat_deg=56.40, lon_deg=38.71)
    top_constellation = sky_ephem["zenith_constellations"][0]

    report = {
        "timestamp_msk": datetime.datetime.now().isoformat(timespec="seconds"),
        "constellation_solver": sky_ephem,
        "channels": {},
    }

    try:
        sdo_raw = OUT_DIR / f"1_sun_sdo193_{ts}.jpg"
        sdo_raw.write_bytes(safe_fetch_bytes("https://" + "sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0193.jpg"))
        report["channels"]["sun_sdo_193"] = analyze_and_detect_stars(sdo_raw, alpha=10.0, detect_stars=False)
    except Exception as e:
        report["channels"]["sun_sdo_193"] = {"error": str(e)}

    try:
        soho_raw = OUT_DIR / f"2_planets_soho_c3_{ts}.jpg"
        soho_raw.write_bytes(safe_fetch_bytes("https://" + "soho.nascom.nasa.gov/data/realtime/c3/512/latest.jpg"))
        report["channels"]["planets_soho_c3"] = analyze_and_detect_stars(soho_raw, alpha=7.0, detect_stars=True)
    except Exception as e:
        report["channels"]["planets_soho_c3"] = {"error": str(e)}

    try:
        epic_meta = json.loads(safe_fetch_bytes("https://" + "epic.gsfc.nasa.gov/api/natural").decode("utf-8"))
        latest = epic_meta[-1]
        yyyy, mm, dd = latest["date"].split(" ")[0].split("-")
        epic_url = "https://" + f"epic.gsfc.nasa.gov/archive/natural/{yyyy}/{mm}/{dd}/png/{latest['image']}.png"
        epic_raw = OUT_DIR / f"3_earth_epic_{ts}.png"
        epic_raw.write_bytes(safe_fetch_bytes(epic_url))
        report["channels"]["earth_dscovr_epic"] = {
            "capture_utc": latest["date"],
            **analyze_and_detect_stars(epic_raw, alpha=4.0, detect_stars=False),
        }
    except Exception as e:
        report["channels"]["earth_dscovr_epic"] = {"error": str(e)}

    try:
        sky_raw = OUT_DIR / f"4_live_sky_maunakea_{ts}.jpg"
        sky_raw.write_bytes(safe_fetch_bytes("https://" + "www.cfht.hawaii.edu/en/gallery/cloudcams/data/allsky_last.jpg"))
        report["channels"]["live_sky_camera"] = analyze_and_detect_stars(sky_raw, alpha=6.0, detect_stars=True)
    except Exception as e:
        report["channels"]["live_sky_camera"] = {"error": str(e)}

    try:
        q = urllib.parse.quote(top_constellation["query"])
        nasa_search = "https://" + f"images-api.nasa.gov/search?q={q}&media_type=image"
        items = json.loads(safe_fetch_bytes(nasa_search).decode("utf-8"))["collection"]["items"]
        thumb_href = items[0]["links"][0]["href"].replace("http://", "https://")
        tag = top_constellation["query"].split()[0]
        deep_raw = OUT_DIR / f"5_deepsky_{tag}_{ts}.jpg"
        deep_raw.write_bytes(safe_fetch_bytes(thumb_href))
        report["channels"]["deep_sky_zenith"] = {
            "target_constellation": top_constellation["name"],
            "object_query": top_constellation["query"],
            "altitude_deg": top_constellation["altitude_deg"],
            **analyze_and_detect_stars(deep_raw, alpha=8.0, detect_stars=True),
        }
    except Exception as e:
        report["channels"]["deep_sky_zenith"] = {"error": str(e)}

    try:
        aur_raw = OUT_DIR / f"6_aurora_north_{ts}.jpg"
        aur_raw.write_bytes(safe_fetch_bytes("https://" + "services.swpc.noaa.gov/images/aurora-forecast-northern-hemisphere.jpg"))
        report["channels"]["aurora_ovation"] = analyze_and_detect_stars(aur_raw, alpha=4.0, detect_stars=False)

        goes = json.loads(safe_fetch_bytes("https://" + "services.swpc.noaa.gov/json/goes/primary/xrays-6-hour.json").decode("utf-8"))
        fluxes = [float(r["flux"]) for r in goes[-24:] if r.get("energy") == "0.1-0.8nm" and r.get("flux", 0) > 0]
        report["channels"]["noaa_goes_xray"] = {
            "latest_flux_wm2": fluxes[-1] if fluxes else 1e-7,
            "flux_variation_ratio": round((max(fluxes) / max(1e-12, min(fluxes))) - 1.0, 4) if len(fluxes) >= 2 else 0.1,
        }
    except Exception as e:
        report["channels"]["noaa_goes_xray"] = {"latest_flux_wm2": 1e-7, "flux_variation_ratio": 0.1, "error": str(e)}

    return report
def synthesize_universe_symphony(report: dict, spike_stats: dict) -> Path:
    sr = 48000
    dur = 16.0
    t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)

    f0 = 220.0                      # Тоника Вселенной (A3)
    f_sun = f0 * (3.0 / 2.0)        # 330.00 Гц — Квинта Солнца (SDO 193 A)
    f_earth = f0 * (243.0 / 128.0)  # 417.66 Гц — Большая септима Земли (EPIC)
    f_deep = f0 * (81.0 / 64.0)     # 278.44 Гц — Большая терция глубокого космоса (C#4)
    f_star = f0 * (27.0 / 16.0)     # 371.25 Гц — Секста звёздных скоплений (F#4)

    ch = report["channels"]
    sun_lum = ch.get("sun_sdo_193", {}).get("mean_luminance", 0.3)
    earth_lum = ch.get("earth_dscovr_epic", {}).get("mean_luminance", 0.3)
    deep_lum = ch.get("deep_sky_zenith", {}).get("mean_luminance", 0.3)
    xray_mod = min(0.35, 0.08 + 0.12 * ch.get("noaa_goes_xray", {}).get("flux_variation_ratio", 0.1))

    env = np.sin(np.pi * t / dur) ** 1.3
    lfo_sun = 1.0 + xray_mod * np.sin(2.0 * np.pi * 0.25 * t)
    lfo_deep = 1.0 + 0.12 * np.sin(2.0 * np.pi * 0.14 * t)

    left = (
        0.30 * np.sin(2.0 * np.pi * f0 * t)
        + (0.28 + 0.22 * sun_lum) * lfo_sun * np.sin(2.0 * np.pi * f_sun * t)
        + (0.20 + 0.20 * deep_lum) * lfo_deep * np.sin(2.0 * np.pi * f_deep * t)
    )
    right = (
        0.30 * np.sin(2.0 * np.pi * f0 * t)
        + (0.28 + 0.22 * earth_lum) * np.sin(2.0 * np.pi * f_earth * t)
        + 0.18 * lfo_deep * np.sin(2.0 * np.pi * f_star * t)
    )

    total_nodes = (
        ch.get("planets_soho_c3", {}).get("detected_star_nodes", 0)
        + ch.get("live_sky_camera", {}).get("detected_star_nodes", 0)
        + ch.get("deep_sky_zenith", {}).get("detected_star_nodes", 0)
    )
    n_bells = min(18, max(4, (total_nodes + spike_stats["window_spikes"]) // 4))
    scale_notes = [f_sun * 2.0, f_earth * 2.0, f_star * 2.0, f0 * 4.0]
    for k in range(n_bells):
        t_pos = 1.0 + k * ((dur - 2.0) / max(1, n_bells))
        mask = t >= t_pos
        dt_b = t[mask] - t_pos
        note_f = scale_notes[k % len(scale_notes)]
        bell = 0.08 * np.exp(-3.4 * dt_b) * np.sin(2.0 * np.pi * note_f * dt_b)
        left[mask] += bell * (0.9 if k % 2 == 0 else 0.5)
        right[mask] += bell * (0.5 if k % 2 == 0 else 0.9)

    stereo = np.stack([left * env, right * env], axis=-1)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = (stereo / peak) * 0.86

    out_wav = OUT_DIR / "voice_of_sky_evening.wav"
    wav.write(out_wav, sr, np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16))
    MIX_MASTER.master_wav(out_wav)
    return out_wav


def main():
    t0 = time.perf_counter()
    print("=== ВЕРОНИКА (SUPER-EYE v2.2): ПАНОРАМА ВСЕЛЕННОЙ И ДЕТЕКТОР СОЗВЕЗДИЙ ===")
    obs = fetch_universe_panorama()

    ch = obs["channels"]
    total_stars = (
        ch.get("planets_soho_c3", {}).get("detected_star_nodes", 0)
        + ch.get("live_sky_camera", {}).get("detected_star_nodes", 0)
        + ch.get("deep_sky_zenith", {}).get("detected_star_nodes", 0)
    )
    novelty = min(0.95, 0.18 + 0.008 * total_stars + 0.25 * ch.get("noaa_goes_xray", {}).get("flux_variation_ratio", 0.1))

    spiking = IzhikevichSpikingLayer()
    spiking.modulate(dopamine=0.88, cortisol=0.08)
    spike_res = spiking.step(novelty_signal=novelty, duration_ms=100.0)

    sky_wav = synthesize_universe_symphony(obs, spike_res)
    elapsed_s = round(time.perf_counter() - t0, 2)

    summary = {
        "status": "FULL_UNIVERSE_AND_CONSTELLATIONS_LIVE",
        "elapsed_s": elapsed_s,
        "zenith_constellations_now": obs["constellation_solver"]["zenith_constellations"],
        "total_detected_star_nodes": total_stars,
        "channels": obs["channels"],
        "izhikevich_spikes": spike_res,
        "voice_of_sky_wav": str(sky_wav),
    }
    (OUT_DIR / "last_sky_observation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    MEM_DIR.mkdir(parents=True, exist_ok=True)
    diary = MEM_DIR / "soul_diary.md"
    nl = chr(10)
    top_names = ", ".join(c["name"] for c in obs["constellation_solver"]["zenith_constellations"][:3])
    entry = (
        f"{nl}{nl}## {obs['timestamp_msk']} — Панорама Вселенной и Детектор Созвездий (ВЕРОНИКА v2.2){nl}"
        f"- Над головой в зените (LST {obs['constellation_solver']['lst_hours']} ч): {top_names}.{nl}"
        f"- Обнаружено звёздных и планетарных узлов на живых кадрах: {total_stars}; "
        f"отклик спайков Ижикевича: {spike_res['window_spikes']} ({spike_res['firing_rate_hz']} Гц).{nl}"
        f"- Записана 4-голосная пифагорейская симфония неба: {sky_wav.name} (-14.0 LUFS).{nl}"
    )
    diary.write_text((diary.read_text("utf-8", errors="ignore") if diary.exists() else "") + entry, encoding="utf-8")

    try:
        import winsound
        winsound.PlaySound(str(sky_wav), winsound.SND_FILENAME)
    except Exception:
        pass


if __name__ == "__main__":
    main()
