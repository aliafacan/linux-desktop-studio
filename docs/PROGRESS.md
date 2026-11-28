# Zorin Desktop Studio – Uygulama İlerleme Kaydı

## Faz 0: Yerel Değişikliklerin Korunması, Lisans ve Regresyon Testleri (Tamamlandı)

- `checkpoint/v2.1.0-wip` (`c1a778d`) yerel kontrol noktası oluşturuldu; kök dizine MIT `LICENSE` eklendi.
- Mevcut ikon ayarları, masaüstü kısayolları, yerleşimler, autoload, watcher ve CLI parametreleri için regresyon testleri eklendi.

## Faz 1: UI Kit Entegrasyonu, Modüler Ana Pencere ve Mevcut Sayfaların Taşınması (Tamamlandı)

- `zorin-ui-kit` (`brand="desktop-studio"`) GTK3 tema köprüsü (`studio/ui/theme_bridge.py`), `system`/`dark`/`light` tema ve `%90`/`%100`/`%110`/`%125` ölçek desteği eklendi.
- `HeaderBar`, `SearchEntry` ve daraltılabilir sol navigasyon (`studio/ui/navigation.py`) kuruldu; `IconSettingsBackend` izole edildi.

## Faz 2: Uygulama Envanteri, Genel XDG Başlangıç Yönetimi ve Watcher Güvenliği (Tamamlandı)

- `studio/core/atomic_io.py`, `redaction.py`, `history.py`, `app_inventory.py`, `studio/desktop/watcher_lock.py`, `studio/startup/xdg_autostart.py`, `studio/ui/pages/startup_page.py`.
- Kontrol noktası: `fefec46` (`checkpoint-faz2`).

## Faz 3: Kullanıcı Servisleri, Süreç/Kaynak Takibi, Günlükler, Tanılama, Genel Bakış ve Paketleme (Tamamlandı)

- `studio/startup/systemd_user.py`, `process_metrics.py`, `journal_reader.py`, `diagnostics.py`, `studio/ui/pages/services_page.py`, `diagnostics_page.py`, `history_page.py`.
- Kontrol noktası: `486925a` (`checkpoint-faz3`).

## Faz 4: Çalışma Ortamı Profilleri (Tamamlandı)

- **Profil Çekirdeği (`studio/profiles/`)**:
  - `models.py`, `schema.py` (JSON derinlik/kayıt/uzunluk sınırları ve hassas anahtar filtresi), `archive.py` (`.zdsprofile` ZIP+JSON, SHA-256 `checksums.json`, yol aşımı/symlink/hardlink/tekrarlanan üye/sıkıştırma bombası reddi), `store.py` (pasif içe aktarma, dışa aktarma, yeniden adlandırma, kopyalama, silme).
  - **Sağlayıcılar (`studio/profiles/providers/`)**:
    - `gnome.py`: İzin verilen `gsettings` şema/anahtar listesi; şema, anahtar, `GVariant` türü, yazılabilirlik ve aralık doğrulaması (`dconf dump/load` yok).
    - `shortcuts.py`: Standart ve relocatable `custom-keybinding` yolları, çakışma tespiti (`detect_shortcut_conflicts`) ve komut içeren kısayollar için `risky` işaretlemesi.
    - `extensions.py`: `gnome-extensions` envanteri ve uyumluluk kontrolü (eksik eklenti otomatik yüklenmez).
    - `layouts.py`: `LayoutStore` (`layouts.json` korunur), çakışma kipleri (`rename`/`replace`/`skip`) ve masaüstü yol aşımı koruması.
    - `startup.py`, `services.py` (yalnızca onaylı `enable`/`disable`, otomatik `start`/`stop`/`restart` yok), `applications.py` (SourceDock `schema: 1`, çapraz dağıtım APT koruması), `tools.py` (yalnızca doğrulanmış Desktop Studio, SourceDock ve ZClone yolları, hassas alanlar hariç).
  - **Orkestrasyon**: `collector.py`, `compatibility.py`, `diff.py` (9 durumlu karşılaştırma), `rollback.py` (`0600` izinli geri dönüş noktaları ve ters sırada geri alma), `restore.py` (`flock` ile eşzamanlı uygulama kilidi, `WatcherPauseController` koordinasyonu ve `RestoreReport`).
- **Arayüz**: `studio/ui/pages/profiles_page.py` (`Yeni Profil`, `İçe Aktar`, `Karşılaştır / Uygula`, `Dışa Aktar`, `Yeniden Adlandır`, `Kopyala`, `Sil`, `Geri Dönüş Noktaları`).
- **Doğrulama**:
  - `xvfb-run -a env PYTHONPATH=. pytest -v tests/`: **32/32 test geçti**.
  - `build_deb.sh`: `dist/zorin-icon-settings_2.1.0_all.deb` içinde `studio/profiles/` doğrulandı.
  - `artifacts/screenshots/faz4-profiles-*.png` ekran görüntüleri üretildi.
- **Açık Kalanlar (Faz 5)**:
  - SourceDock ile profil uygulama kurulum planı devri entegrasyon sözleşmesi, temiz kurulum/yükseltme ve tam Flatpak derleme doğrulaması.
