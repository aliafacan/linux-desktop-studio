# Zorin Desktop Studio – Uygulama İlerleme Kaydı

## Faz 0: Yerel Değişikliklerin Korunması, Lisans ve Regresyon Testleri (Tamamlandı)

- `checkpoint/v2.1.0-wip` (`c1a778d`) yerel kontrol noktası oluşturuldu; kök dizine MIT `LICENSE` eklendi.
- Mevcut ikon ayarları, masaüstü kısayolları, yerleşimler, autoload, watcher ve CLI parametreleri için regresyon testleri eklendi.

## Faz 1: UI Kit Entegrasyonu, Modüler Ana Pencere ve Mevcut Sayfaların Taşınması (Tamamlandı)

- `zorin-ui-kit` (`brand="desktop-studio"`) GTK3 tema köprüsü (`studio/ui/theme_bridge.py`), `system`/`dark`/`light` tema ve `%90`/`%100`/`%110`/`%125` ölçek desteği eklendi.
- `HeaderBar`, `SearchEntry` ve daraltılabilir sol navigasyon (`studio/ui/navigation.py`) kuruldu; `IconSettingsBackend` izole edildi.

## Faz 2: Uygulama Envanteri, Genel XDG Başlangıç Yönetimi ve Watcher Güvenliği (Tamamlandı)

- **Güvenlik ve Çekirdek (`studio/core/`, `studio/desktop/`)**:
  - `studio/core/atomic_io.py`: Atomik dosya/JSON yazımı (`NamedTemporaryFile` + `fsync` + `replace`), sembolik bağ ve yol aşımı koruması (`safe_resolve_under`).
  - `studio/core/redaction.py` ve `studio/core/history.py`: Hassas bilgi maskeleme ve sınırlı işlem geçmişi (`history.json`).
  - `studio/desktop/watcher_lock.py` ve `desktop_watcher.py`: Süreçler arası `fcntl.flock` tek örnek kilidi, çökme sonrası otomatik kilit bırakma ve TTL/PID denetimli geçici duraklatma sözleşmesi (`WatcherPauseController`).
- **Uygulama Envanteri (`studio/core/app_inventory.py`, `ui.py`)**:
  - Salt okunur APT/Flatpak/Snap/AppImage envanteri, kurulum kapsamı (`user`/`system`), bozuk `.desktop` tespiti, SourceDock `schema: 1` JSON dışa aktarımı ve kuruluysa `sourcedock --details <DESKTOP_ID>` entegrasyonu (SourceDock yoksa bağımsız çalışma).
- **Genel XDG Başlangıç Yöneticisi (`studio/startup/xdg_autostart.py`, `studio/ui/pages/startup_page.py`)**:
  - `XDG_CONFIG_HOME` / `XDG_CONFIG_DIRS` öncelik sırası, `Hidden`/`OnlyShowIn`/`NotShowIn`/`TryExec` değerlendirmesi, kullanıcı düzeyinde override, oluşturma/düzenleme/kaldırma, onaylı test çalıştırma (`shell=False`), bozuk symlink ve güven düzeyli yinelenen girdi tespiti, Studio'nun `AutostartManager` / `WatcherAutostartManager` girdilerinin korunması ve eşzamanlı dosya değişimlerinin `Gio.FileMonitor` ile izlenmesi.
- **Faz 2 Kontrol Noktası**: `fefec46` (`checkpoint-faz2`).

## Faz 3: Kullanıcı Servisleri, Süreç/Kaynak Takibi, Günlükler, Tanılama, Genel Bakış ve Paketleme (Tamamlandı)

- **Systemd Sağlayıcısı (`studio/startup/systemd_user.py`, `studio/ui/pages/services_page.py`)**:
  - `systemctl --user` servis, timer ve socket birimleri; `UnitFileState` ile `ActiveState`/`SubState` ayrımı; `static`/`masked`/`generated`/`transient`/`indirect` durumları; sistem servisleri, socket'ler ve kritik GNOME birimleri için salt okunur koruma; `SourcePath` ile XDG autostart eşleştirmesi.
- **Süreç ve Kaynak Takibi (`studio/startup/process_metrics.py`)**:
  - `/proc/<pid>` üzerinden PID, `start_ticks` (PID yeniden kullanımı korumalı), zaman aralıklı CPU% ölçümü (elde edilemiyorsa `Bilinmiyor`), RAM (`VmRSS`) ve `exact`/`probable`/`unknown` eşleşme güven düzeyi.
- **Günlükler, Tanılama, Genel Bakış ve İşlem Geçmişi**:
  - `studio/startup/journal_reader.py` (`journalctl --user`, mevcut/önceki açılış, seviye/metin araması, kopyalama, maskeli dışa aktarma).
  - `studio/startup/diagnostics.py` ve `studio/ui/pages/diagnostics_page.py` (bozuk girdiler, eksik ikililer, geçersiz çalışma dizini, uyumsuz koşullar, yinelenenler, başarısız servisler, watcher çakışması).
  - `studio/ui/pages/history_page.py` ve `ui.py` (`refresh_overview_metrics()` gerçek sayılarla bağlandı).
- **Paketleme ve Test Doğrulaması**:
  - `build_deb.sh` ve `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.json` `studio/` paket ağacı ve `LICENSE` ile güncellendi; `build_deb.sh` içine `python3-zorin-ui-kit-gtk3 (>= 0.4.1)` bağımlılığı eklendi ve `dist/zorin-icon-settings_2.1.0_all.deb` başarıyla üretildi.
  - `xvfb-run -a env PYTHONPATH=. pytest -v tests/`: **25/25 test geçti**.
- **Açık Kalanlar (Faz 4 & Faz 5)**:
  - `.zdsprofile` çalışma ortamı profilleri, pasif diff/uyumluluk kontrolü, öğe bazında onay ve geri dönüş noktası (Faz 4).
  - SourceDock ile profil kurulum planı devri, temiz kurulum/yükseltme ve tam Flatpak derleme doğrulaması (Faz 5).
