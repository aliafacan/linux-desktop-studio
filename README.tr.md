# Zorin Desktop Studio

Zorin OS ve GNOME tabanlı Linux dağıtımları için Python ve GTK3 tabanlı masaüstü ve sistem yönetim merkezi.

[English Documentation](README.md)

## Özellikler (v3.0.0)

- **Masaüstü Simgeleri, Kısayollar ve Yerleşimler:** Masaüstü simge ayarları, `.desktop` kısayol düzenleyici ve yerleşim yedekleme/geri yükleme.
- **GNOME Eklenti Yöneticisi (`studio/extensions`):** Kullanıcı/sistem eklentilerini listeleme, GNOME Shell sürüm uyumluluğu, çakışma uyarıları ve güvenli arşiv kurulumu.
- **Sistem ve Donanım Bilgileri (`studio/system_info`):** Dağıtım, çekirdek, işlemci, RAM/swap/zram, GPU (`nvidia-smi` güvenli fallback), depolama, batarya ve anonimleştirilmiş Metin/JSON/Markdown rapor dışa aktarımı.
- **Gelişmiş Masaüstü Ayarları (`studio/desktop_settings`):** Şema, anahtar, tür, aralık ve yazılabilirlik doğrulamalı GSettings kontrolleri.
- **Güç Yönetimi (`studio/power`):** Hazırda bekletme hazırlık denetimi, Polkit izinleri, geri alınabilir GRUB/initramfs yedekleri, güç profilleri ve uyku zamanlayıcıları.
- **Çalışma Alanı Profilleri (`studio/profiles`):** `.zdsprofile` içe/dışa aktarma, uyumluluk raporu, diff önizleme, eklenti durumu geri yükleme ve çökme kurtarma.
- **Flatpak İzinleri (`studio/permissions`):** Manifest ve `--user` override ayrımı, riskli izin uyarıları ve güvenli sıfırlama.
- **Sistem Bakımı (`studio/maintenance`):** Gerçek sağlık kontrolleri ve kullanıcı onaylı güvenli önbellek temizliği.
- **SourceDock Entegrasyonu (`studio/core/integration.py`):** Sürümlendirilmiş CLI/JSON sözleşmesi (`contract_version: 2`, `docs/INTEGRATION.md`).

## Test ve Paketleme

```bash
python3 -m compileall -q main.py ui.py studio tests
xvfb-run -a env PYTHONPATH=. pytest -v tests/
bash build_deb.sh
```

## Lisans

MIT Lisansı — ayrıntılar için [LICENSE](LICENSE) ve [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyalarına bakın.
