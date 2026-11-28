# Zorin Desktop Studio (v3.0.0)

Zorin OS ve Ubuntu/GNOME için Zorin UI Kit (`MIT`) tabanlı GTK3 masaüstü yönetim aracı.

- İngilizce belge: [README.md](README.md)

## Özellikler

- **Genel Bakış**: Uygulamalar, başlangıç girdileri, kullanıcı servisleri, tanılama, yerleşimler ve SourceDock durumu özeti.
- **Masaüstü**: İkon boyutu/aralığı ayarları (Zorin Desktop Icons uzantısı varsa), `.desktop` kısayol düzenleyici ve `DesktopWatcher` destekli masaüstü yerleşimleri.
- **Sistem**: Salt okunur uygulama envanteri (`schema: 1` dışa aktarma + SourceDock yönlendirmesi), XDG başlangıç yöneticisi, kullanıcı systemd servisleri/timer'ları, `/proc` kaynak takibi, `journalctl` günlükleri ve tanılama.
- **Çalışma Ortamı**: Seçmeli `.zdsprofile` yedekleme, pasif içe aktarma, uyumluluk/fark önizlemesi ve geri dönüş noktaları.

## Çalıştırma ve Paketleme

```bash
python3 main.py
./build_deb.sh
```

Ayrıntılar için [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md) ve [docs/INTEGRATION.md](docs/INTEGRATION.md) belgelerine bakın.
