# shortform-video-engine

[![Lisans: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](./pyproject.toml)

**[English](./README.md) · [Türkçe](./README.tr.md)**

Harici Python paketi gerektirmeden çalışan, deterministik **Voice-First (Önce Ses)** dikey kısa video motoru (`1080×1920 @ 30fps`, `FFmpeg` + `ffprobe`).

Önce görseli kesip sesi dar kalıba sıkıştırmak (konuşma çakışması ve kesilme üretir) yerine, **ses sürelerini tek kaynak kabul eder**:

1. **Ses parçalarını ölçer (`ffprobe`):** En az `0.15 sn` nefes boşluğu bırakarak `timeline.json` üretir; çakışma varsa üretimi durdurur.
2. **4K süper örneklemeli (`4320px`) görsel hareketi:** `zoompan` kamera hareketlerini 4K tuvalde işleyip `1080×1920` çıktısına düşürerek piksel titremesini yok eder.
3. **3 katmanlı ses miksi:** Milisaniye hassasiyetinde dış ses + konuşmada otomatik kısılan (sidechain) müzik + `-16 LUFS` yayın standardı.
4. **Yayın öncesi doğrulama:** Çözünürlük, `h264`/`aac` kodekleri, `+faststart` ve ses desibel sınırlarını kontrol eder.

## Hızlı Başlangıç

Gereksinimler: **Python 3.10+** ve sistemde kurulu **`ffmpeg` / `ffprobe`**.

```bash
git clone https://github.com/Korzgun/shortform-video-engine.git
cd shortform-video-engine

# Örnek sahneleri ve sesleri üretip eksiksiz 9:16 video render alır:
PYTHONPATH=src python3 examples/demo_short.py
```

CLI kurulumu için:

```bash
pip install -e .
sfve demo --out-dir demo_output
sfve verify demo_output/demo_short.mp4
```

## Lisans

MIT — [Korzgun](https://github.com/Korzgun) ([X @korzgun_ai](https://x.com/korzgun_ai))
