# Zorin Desktop Studio – Projeler Arası Teknik İnceleme ve Genişletme Planı

Bu belge; **Zorin Desktop Studio** (`/home/ali/Desktop/projeler/zorin/icon_settings`), **SourceDock** (`/home/ali/Desktop/projeler/zorin/app_manager`) ve **Zorin UI Kit** (`/home/ali/Desktop/projeler/zorin/zorin-ui-kit`) depolarının mevcut durumunu, yeniden kullanılabilecek bileşenlerini, lisans ve entegrasyon sınırlarını, güvenlik/geriye uyumluluk gereksinimlerini ve iki yeni modül (**Başlangıç ve Arka Plan Yöneticisi** ile **Çalışma Ortamı Profilleri**) için aşamalı uygulama planını belgeler.

---

## 1. Üç Projenin Mevcut Durum Analizi

### 1.1 Zorin Desktop Studio (`icon_settings`)

- **Depo ve Git Durumu**:
  - Dizin: `/home/ali/Desktop/projeler/zorin/icon_settings`
  - Git Remote: `https://github.com/aliafacan/zorin-desktop-studio.git`
  - Dal / Etiket: `main`, son commit `5cce2f9` (`tag: v2.1.0`)
  - Çalışma Ağacı Durumu: Commit edilmemiş yerel değişiklikler içeriyor (`backend.py`, `build_deb.sh`, `i18n.py`, `theme.py`, `ui.py`, `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.flathub.json`, `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.json`) ve izlenmeyen (untracked) `applications.py` (1059 satır), `flathub/`, `.vscode/` dosyaları mevcut.
- **Lisans**:
  - `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.metainfo.xml` dosyasında `<project_license>MIT</project_license>` ve `<metadata_license>CC0-1.0</metadata_license>` tanımlıdır. Depo kökünde henüz `LICENSE` dosyası bulunmamaktadır (eklenmesi gerekir).
- **Mimari ve Mevcut Davranışlar**:
  - Düz kök dizinli Python + GTK3 (`gi.require_version("Gtk", "3.0")`) uygulamasıdır; `main.py` ve `zorin-icon-settings.py` üzerinden başlatılır.
  - **CLI Parametreleri (`main.py`)**: `--restore-startup-layout` (oturum açılışında seçili düzeni geri yükler) ve `--watch-desktop` (`GLib.MainLoop` ile `DesktopWatcher` çalıştırır).
  - **İkon Ayarları (`backend.py`, `constants.py`)**: `org.gnome.shell.extensions.zorin-desktop-icons` GSettings şeması üzerinden `icon-size` anahtarını okur/yazar; `enums.js` dosyasındaki `ICON_SIZE`, `ICON_WIDTH`, `ICON_HEIGHT` haritalarını günceller ve `pkill -f ding.js` ile masaüstü ikonlarını yeniler. `custom` seçeneği şemada yoksa `/usr/share/glib-2.0/schemas/` üzerinde `glib-compile-schemas` için uygulama içi sudo parolası ister (`AuthRequiredError`).
  - **Masaüstü `.desktop` Düzenleyicisi (`desktop_entries.py`)**: `DesktopEntryStore`, masaüstü dizinindeki (`xdg-user-dir DESKTOP` veya `~/Desktop`) `.desktop` dosyalarını `ConfigParser` ile okur; `Name`, `Icon`, `Exec`, `Comment` ve dosya adını düzenleyip izin modunu (`os.chmod`) koruyarak kaydeder.
  - **Masaüstü Düzenleri (`desktop_layouts.py`, `layout_store.py`)**: `DesktopLayoutService`, `gio info -a metadata::nautilus-icon-position` ve `gio set -t string ... metadata::nautilus-icon-position` (Flatpak içinde `flatpak-spawn --host` üzerinden) ile ikon koordinatlarını okur/geri yükler. `LayoutStore` düzenleri `~/.local/share/zorin-desktop-studio/layouts.json` dosyasında saklar.
  - **Autoload ve Watcher (`autostart.py`, `desktop_watcher.py`)**:
    - `AutostartManager`: `~/.config/autostart/zorin-desktop-studio-autoload.desktop` dosyasını yönetir (`--restore-startup-layout`).
    - `WatcherAutostartManager`: `~/.config/autostart/zorin-desktop-studio-watcher.desktop` dosyasını yönetir (`--watch-desktop`).
    - `DesktopWatcher`: Masaüstü dizinini `Gio.FileMonitor` ile izler; `DELETED`, `CREATED`, `MOVED_IN`, `MOVED_OUT`, `RENAMED` olaylarında 3000 ms (`_DEBOUNCE_MS`) gecikmeyle `startup_layout_key` düzenini yeniden uygular.
  - **Tema ve Tercihler (`theme.py`, `preferences.py`, `i18n.py`)**: `PreferencesStore` `~/.config/zorin-icon-settings/settings.json` içinde `language` (`tr`/`en`), `theme` (`dark`/`light`) ve `startup_layout_key` tutar. `theme.py` `window.icon-settings-window` CSS sınıfını kullanır; sistem teması (`system`) ve arayüz ölçeği (`scale`) desteği henüz yoktur.
  - **Taslak Uygulamalar Sekmesi (`applications.py`, `ui.py`)**: Commit edilmemiş değişikliklerde `Gtk.Notebook` içine 4. sekme (`_build_applications_page`) ve `applications.py` eklenmiştir (bölüm 3'te detaylandırılmıştır).
- **Bağımlılıklar ve Paketleme**:
  - `python3 (>= 3.10)`, `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-glib-2.0`.
  - `.deb` (`build_deb.sh`) ve Flatpak (`packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.json`, GNOME Platform 46, `--filesystem=home`, `--talk-name=org.freedesktop.Flatpak`).
- **Testler**:
  - Depoda `tests/` dizini ve otomatik birim/UI testi bulunmamaktadır.

---

### 1.2 SourceDock (`app_manager`)

- **Depo ve Git Durumu**:
  - Dizin: `/home/ali/Desktop/projeler/zorin/app_manager`
  - Git Remote: `https://github.com/aliafacan/SourceDock.git`
  - Dal / Etiket: `main`, son commit `3faf797` (`tag: v2.0.0`), temiz çalışma ağacı.
- **Lisans**:
  - **GNU GPL v3** (`LICENSE`), AppStream metaverisi `CC0-1.0`.
- **Mimari**:
  - Katmanlı paket yapısı (`sourcedock/`):
    - `sourcedock/core/`: GTK'den bağımsız çekirdek modeller (`models.py`), uygulama listesi dışa/içe aktarma (`app_lists.py`), atomik JSON yazımı (`json_store.py`), işlem/kilit serileştirme (`transactions.py`), komut yürütücü ve parola maskeleme (`runner.py`, `process.py`), hata tipleri (`errors.py`), geçmiş (`history.py`), bildirimler (`notifications.py`).
    - `sourcedock/backend/`: Paket sağlayıcıları (`apt.py`, `dnf.py`, `pacman.py`, `zypper.py`, `flatpak.py`, `snap.py`, `appimage.py`, `portable.py`, `firmware.py`), koordinatör (`manager.py` — `ApplicationRegistry`), başlangıç yöneticisi (`autostart.py`), güvenli arşiv çıkarma (`archive_safety.py`), `.desktop` tarayıcı (`scanner.py`), önbellek (`inventory_cache.py`), güncelleme ve kaynak yönetimi (`updates.py`, `sources.py`, `mime_integration.py`).
    - `sourcedock/ui/`: `window.py` (`MainWindow`), `views/` (`shell_view.py`, `installed_view.py`, `store_view.py`, `packages_view.py`, `operations_view.py`, `updates_view.py`, `settings_view.py`, `advanced_view.py`, `help_view.py`) ve `components/` (`common.py`, `autostart_dialog.py`, `app_details_dialog.py`, `progress.py`, `toast.py`, `view_state.py`, `dialogs.py`, `cleanup_dialog.py`, `permissions_dialog.py`, `package_installer_dialog.py`, `removal.py`).
- **Öne Çıkan Altyapılar**:
  - **Başlangıç Yöneticisi (`sourcedock/backend/autostart.py` + `sourcedock/ui/components/autostart_dialog.py`)**: Hem `~/.config/autostart` hem `/etc/xdg/autostart` girdilerini okur; `Hidden=true` / `X-GNOME-Autostart-enabled=false` ile sistem girdilerini kullanıcı düzeyinde devre dışı bırakabilir; yeni girdi oluşturma, düzenleme (`normal` / `background` / `terminal` kipleri), kaldırma ve test çalıştırma (`run_autostart_entry`) sunar.
  - **Uygulama Envanteri ve Dışa/İçe Aktarma (`sourcedock/backend/manager.py`, `sourcedock/core/app_lists.py`, `sourcedock/core/models.py`)**: `UnifiedApplication` ve `ApplicationSnapshot` modelleri ile çoklu kaynak envanteri toplar; `export_applications()` ile `schema: 1` JSON sözleşmesi üretir; `plan_restore()` dağıtım/uzak depo/kurulu olma durumuna göre `RestoreItem` planı oluşturur.
  - **Güvenli Arşiv İşleme (`sourcedock/backend/archive_safety.py`)**: Zip ve tar arşivlerinde yol kaçışı (`..`, mutlak yol, `:`, `\`), sembolik bağ, özel dosya, üye sayısı (`MAX_MEMBERS = 20_000`), dosya/toplam boyut (`MAX_FILE_BYTES = 1 GiB`, `MAX_TOTAL_BYTES = 2 GiB`) ve sıkıştırma oranı (`MAX_COMPRESSION_RATIO = 200`) sınırlarını denetler.
  - **Ayar Yönetimi (`sourcedock/preferences.py`)**: `system` / `dark` / `light` tema, `90` / `100` / `110` / `125` ölçek, `write_json` ile atomik (`0o600`) kayıt.
- **Testler ve CI**:
  - `tests/` altında 36 test dosyası (`test_app_lists.py`, `test_startup_inventory.py`, `test_safety.py`, `test_ui_workflows.py`, `test_theme_contract.py`, `test_toast.py`, vb.).
  - `.github/workflows/ci.yml`: Ubuntu 22.04 ve 24.04 üzerinde `ruff check .` (statik/güvenlik denetimi `pyproject.toml`), `compileall`, `.deb` derleme ve `xvfb-run` + `openbox` ile `tools/run_tests.py --require-wm`.

---

### 1.3 Zorin UI Kit (`zorin-ui-kit`)

- **Depo ve Git Durumu**:
  - Dizin: `/home/ali/Desktop/projeler/zorin/zorin-ui-kit`
  - Dal / Etiket: `main`, son commit `f3c4ec4` (`tag: v0.4.1`), temiz çalışma ağacı (remote tanımlı değil).
- **Lisans ve Kurallar**:
  - **MIT** (`LICENSE`). `AGENTS.md` ve `README.md` uyarınca kodlar sıfırdan yazılmıştır; SourceDock GPL-3.0 kodu içermez.
  - Mimari sınırları (`AGENTS.md`): `zorin_ui.core` GTK/GI bağımlılığı içeremez; `zorin_ui.gtk3` ve `zorin_ui.gtk4` birbirini import edemez; backend/sistem mantığı UI Kit'e yerleştirilemez.
- **Tokenlar ve Markalama (`tokens/`, `src/zorin_ui/_tokens/`)**:
  - `semantic.json`: Açık/koyu mod için `background`, `surface`, `surfaceRaised`, `textPrimary`, `textSecondary`, `border`, `actionPrimary`, `onActionPrimary`, `focus`, `success`, `warning`, `error`; ayrıca `spacing`, `radius`, `typography` (`scaleOptions: [0.9, 1.0, 1.1, 1.25]`), `density` (`controlMinHeight: 36`, `touchTargetMin: 44`, `contentMaxWidth: 920`), `motion`.
  - Marka profilleri: `tokens/brands/desktop-studio.json` (`light: #1A5FB4`, `dark: #63B3ED`), `tokens/brands/sourcedock.json` (`light: #806000`, `dark: #F3CE45`), `zclone.json`, `default.json`.
- **GTK3 Bileşenleri ve Örnekler (`src/zorin_ui/gtk3/`, `examples/`)**:
  - `zorin_ui.gtk3.theme.build_css(brand, mode, scale)`: `@define-color kit_*` değişkenleri, `.kit-window`, `.kit-headerbar`, `.kit-sidebar`, `.kit-nav-btn`, `.kit-card`, `.filter-chip`, `.kit-status-*`, ölçekli tipografi.
  - `zorin_ui.gtk3.components`: `PageHeaderBox` / `page_header`, `info_row`, `status_label`, `set_status_label`, `inline_banner`, `empty_state`, `resolve_symbolic_icon`.
  - Örnekler: `src/zorin_ui/gtk3/demo.py` (yan menü, `HeaderBar`, dar/geniş pencere duyarlılığı, sistem teması algılama), `examples/gtk3_page_header.py`, `examples/gtk3_status_components.py`, `examples/gtk3_demo/main.py`.
- **Paketleme ve Testler**:
  - `packaging/build_deb.sh`: `python3-zorin-ui-kit` (ortak), `python3-zorin-ui-kit-gtk3` (`python3-gi`, `gir1.2-gtk-3.0`) ve `python3-zorin-ui-kit-gtk4` bölünmüş paketlerini üretir.
  - `tests/`: 6 test dosyası (`test_core.py` ve `test_css.py` yerel `.venv/bin/pytest` ile 12/12 geçti).

---

## 2. Yeniden Kullanılabilecek Gerçek Sınıf, Fonksiyon ve Bileşenler

### 2.1 Lisans Uyumluluğu Değerlendirmesi (Kritik Ön Koşul)

- **Zorin UI Kit (`MIT`) → Desktop Studio (`MIT`)**: Doğrudan uyumludur; `zorin-ui-kit` paket bağımlılığı olarak import edilebilir.
- **SourceDock (`GPL-3.0`) → Desktop Studio (`MIT`)**: **Doğrudan kod kopyalama lisans uyumsuzluğu yaratır.** GPL-3.0 kodunun MIT projeye kopyalanması türetilmiş eserin tamamını GPL-3.0 kapsamına sokar.
- **Önerilen Çözüm**:
  1. **UI Kit'e backend taşınmaz** (`zorin-ui-kit/AGENTS.md` kuralı).
  2. SourceDock işlevleri **iki yolla** yeniden kullanılır:
     - **Yöntem A (Önerilen — Sıfır Copyleft Bulaşması)**: Çalışma zamanında gevşek bağlı entegrasyon (JSON sözleşmesi uyumluluğu + sistemde `sourcedock` kuruluysa opsiyonel CLI/dosya köprüsü, kurulu değilse Desktop Studio'nun MIT lisanslı hafif yerel sağlayıcısı/okuyucusu).
     - **Yöntem B (Ortak Kütüphane — Telif Sahibi Onayı ile)**: Her iki projenin de telif sahibi aynı olduğu için (`Ali Afacan`), ortak başlangıç/arşiv/JSON/envanter yardımcıları SourceDock'tan ayrı bir **MIT lisanslı** ortak pakete (ör. `zorin-core-utils` veya `zorin-desktop-common`) çıkarılıp her iki projede kullanılabilir.

### 2.2 Yeniden Kullanım Envanteri

| Kaynak Proje | Dosya Yolu | Sınıf / Fonksiyon / Bileşen | Kullanım Biçimi |
|---|---|---|---|
| **Zorin UI Kit** | `src/zorin_ui/core/tokens.py` | `load_tokens()`, `TokenSet`, `BRAND_PROFILES` (`"desktop-studio"`) | Doğrudan import (`MIT`) |
| **Zorin UI Kit** | `src/zorin_ui/core/status.py` | `StatusRole`, `STATUS_ICONS`, `status_colors()`, `status_role_label()` | Doğrudan import (`MIT`) |
| **Zorin UI Kit** | `src/zorin_ui/gtk3/theme.py` | `build_css(brand="desktop-studio", mode=..., scale=...)` | Doğrudan import (`MIT`) |
| **Zorin UI Kit** | `src/zorin_ui/gtk3/components.py` | `PageHeaderBox`, `page_header()`, `info_row()`, `status_label()`, `set_status_label()`, `inline_banner()`, `empty_state()`, `resolve_symbolic_icon()` | Doğrudan import (`MIT`) |
| **Zorin UI Kit** | `src/zorin_ui/gtk3/demo.py` | `_detect_system_dark()`, dar pencere sidebar daraltma kalıbı | Referans kalıp (`MIT`) |
| **Desktop Studio** | `layout_store.py` | `LayoutStore`, `LayoutRecord`, `LAYOUTS_PATH` | Mevcut sözleşme korunur |
| **Desktop Studio** | `desktop_layouts.py` | `DesktopLayoutService`, `LayoutSnapshot`, `LayoutError` | Doğrudan kullanım + profillere bağlama |
| **Desktop Studio** | `desktop_entries.py` | `DesktopEntryStore`, `DesktopEntryInfo` | Doğrudan kullanım |
| **Desktop Studio** | `autostart.py` | `AutostartManager`, `WatcherAutostartManager`, `AUTOSTART_DIR` | Mevcut API korunarak genişletilir |
| **Desktop Studio** | `desktop_watcher.py` | `DesktopWatcher` | Kilit ve profil duraklatma desteğiyle korunur |
| **Desktop Studio** | `backend.py` | `IconSettingsBackend`, `SessionState`, `AuthRequiredError` | Mevcut haliyle korunur |
| **SourceDock** | `sourcedock/core/app_lists.py` | `export_applications()`, `plan_restore()`, `RestoreItem`, `schema: 1` sözleşmesi | JSON şema sözleşmesi korunur; kod paylaşımı lisans kararına bağlı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/core/models.py` | `UnifiedApplication`, `ApplicationSnapshot`, `ApplicationIssue`, `DesktopEntry` | Şema/alan uyumluluğu referansı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/backend/autostart.py` | `AutostartEntry`, `list_autostart_entries()`, `toggle_autostart_entry()`, `create_user_autostart_entry()`, `update_autostart_entry()`, `remove_user_autostart_entry()`, `detect_autostart_mode()`, `unwrap_autostart_exec()` | Ortak başlangıç sözleşmesi referansı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/backend/archive_safety.py` | `safe_extract_archive()`, `_target()`, `_check_size()`, boyut/oran sabitleri | Güvenlik tasarım referansı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/core/json_store.py` | `write_json()` (atomik `NamedTemporaryFile` + `fsync` + `0o600` + `replace`) | Atomik yazma deseni referansı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/core/runner.py` | `CommandRunner`, `OperationState`, `OperationContext` | Uzun işlem ve zaman aşımı yönetimi referansı (`GPL-3.0`) |
| **SourceDock** | `sourcedock/ui/components/toast.py` | `ToastHost`, `ToastNotification` | Non-modal bildirim/geri alma deseni referansı |
| **SourceDock** | `sourcedock/ui/views/shell_view.py` | `ShellViewMixin` (`HeaderBar`, `SearchEntry`, sidebar daraltma) | İkincil UI düzen referansı |

---

## 3. SourceDock ve Desktop Studio Arasındaki Tekrar Eden Özellikler

Desktop Studio çalışma ağacında şu anda **commit edilmemiş** olarak bulunan `applications.py` ve `ui.py` değişiklikleri incelendiğinde, SourceDock ile doğrudan örtüşen ve tekrar eden yapılar tespit edilmiştir:

1. **Uygulama Envanteri ve Paket Sağlayıcıları (Doğrudan Tekrar)**:
   - `icon_settings/applications.py` (izlenmeyen dosya) içindeki `UnifiedApplication`, `ApplicationIssue`, `ApplicationSnapshot`, `DesktopEntry`, `CommandRunner`, `DesktopEntryScanner`, `AptProvider`, `FlatpakProvider`, `SnapProvider`, `AppImageProvider` ve `ApplicationRegistry` sınıfları, SourceDock'un `sourcedock/core/models.py`, `sourcedock/core/runner.py`, `sourcedock/backend/scanner.py` ve `sourcedock/backend/manager.py` modüllerinin basitleştirilmiş bir kopyasıdır.
   - `icon_settings/ui.py` içindeki `_build_applications_page` (filtre çipleri, arama, güncelleme kontrolü, `OperationProgressWindow`) SourceDock'un `installed_view.py` + `progress.py` işlevselliğini çoğaltmaktadır.
   - **Karar**: Desktop Studio bir paket yöneticisi/mağaza değildir. Gereksinimlere göre Desktop Studio'nun paket kurma/kaldırma/güncelleme motorunu çoğaltması değil, **Çalışma Ortamı Profilleri** için SourceDock uyumlu (`schema: 1`) hafif bir uygulama envanteri okuyucusu/dışa aktarıcısı sunması ve kuruluysa SourceDock'u tetikleyebilmesi gerekir. Commit edilmemiş `applications.py` taslağı ya envanter okuma alt kümesine indirgenmeli ya da paket yönetim mantığı temizlenmelidir.
2. **XDG Autostart Yönetimi**:
   - Desktop Studio `autostart.py` yalnızca kendi 2 `.desktop` dosyasını (`zorin-desktop-studio-autoload.desktop` ve `zorin-desktop-studio-watcher.desktop`) yönetir.
   - SourceDock `sourcedock/backend/autostart.py` ise genel `~/.config/autostart` ve `/etc/xdg/autostart` girdilerini listeler, açar/kapatır, düzenler.
   - **Hedef**: İki proje aynı XDG autostart dizinini ve anahtarlarını (`Hidden`, `X-GNOME-Autostart-enabled`) okur/yazar; Desktop Studio'nun kendi özel dosyalarını bozmadan genel başlangıç yöneticisi eklenmelidir.
3. **Tema, Tercih ve Çoklu Dil Altyapısı**:
   - Her iki projede de `preferences.py`, `theme.py` ve `i18n.py` ayrı ayrı tutulmaktadır. Hatta Desktop Studio'daki `window.icon-settings-window` CSS sınıfı SourceDock'un `common.py` dosyasında hâlâ miras olarak durmaktadır.
   - **Hedef**: Görsel katman `zorin-ui-kit` üzerinden birleştirilmelidir.
4. **Flatpak Host Köprüsü (`flatpak-spawn --host`)**:
   - `backend.py`, `desktop_layouts.py`, `desktop_entries.py` ve `sourcedock/core/runner.py` içinde ayrı ayrı `_detect_host_bridge()` yazılmıştır. Tek bir ortak `host_bridge` / `command_runner` yardımcısında toplanmalıdır.

---

## 4. UI Kit Bileşenlerinin Yeni Ekranlarla Eşleştirilmesi

Yeni tasarım sistemi oluşturulmayacak; `zorin-ui-kit` (`brand="desktop-studio"`) birincil kaynak, SourceDock'un `shell_view.py`, `settings_view.py`, `autostart_dialog.py` ve `installed_view.py` düzenleri ikincil referans olarak kullanılacaktır.

| Desktop Studio Ekranı / Bölümü | UI Kit (`zorin_ui.gtk3`) Bileşeni | SourceDock Referansı | Eksik Bileşen / Önerilen Genişletme |
|---|---|---|---|
| **Ana Pencere Kabuğu** (`HeaderBar`, Sidebar, Arama) | `theme.build_css(brand="desktop-studio", mode, scale)`, `.kit-window`, `.kit-headerbar`, `.kit-sidebar`, `.kit-nav-btn` | `shell_view.py` (`HeaderBar` + `SearchEntry` + daraltılabilir sol menü, 1200px breakpoint) | `zorin_ui.gtk3.demo.DemoWindow` içindeki sidebar/breakpoint kalıbı henüz `zorin_ui.gtk3.components` içinde paketlenmemiş; `SidebarShell` / `NavItem` olarak UI Kit'e eklenmesi önerilir. |
| **Sayfa Başlıkları** (Tüm sekmeler) | `PageHeaderBox` / `page_header(title, subtitle, compact=False, actions=...)` | `installed_view.py` | Mevcut bileşen doğrudan yeterli. |
| **Başlangıç ve Arka Plan Yöneticisi** — Özet & Uyarılar (Bozuk/Yinelenen girdi) | `inline_banner(..., role="warning"\|"error"\|"info")`, `status_label()`, `set_status_label()` | `autostart_dialog.py`, `common.py` | Mevcut bileşenler yeterli. |
| **Başlangıç ve Arka Plan Yöneticisi** — Filtreler (Tümü / XDG / Kullanıcı Servisleri / Timer / Sistem Salt-Okunur / Sorunlu) | CSS `.filter-chip` (`gtk3/theme.py`) | `installed_view.py` (`FlowBox` + `ToggleButton.filter-chip`) | UI Kit `gtk3/components.py` içine `filter_chip_bar()` eklenebilir. |
| **Başlangıç ve Arka Plan Yöneticisi** — Girdi ve Servis Satırları (CPU/RAM, PID, Durum) | `info_row()`, `.kit-card`, `STATUS_ICONS` | `autostart_dialog.py` satır düzeni + ikon çözümleme | Durum rozeti (`kit-badge` / `status_badge`) ve tekil servis aksiyon çubuğu için UI Kit kuralına uygun hafif CSS sınıfı önerilir. |
| **Başlangıç ve Arka Plan Yöneticisi** — Boş / Hata / Yükleniyor Durumu | `empty_state(title, subtitle, icon_name, action_label, on_action)` | `ContentState` (`common.py`) | Yükleniyor durumu için `Gtk.Spinner` destekli `loading_state()` veya `ContentState` benzeri bileşen UI Kit'e eklenebilir. |
| **Başlangıç ve Arka Plan Yöneticisi** — Hata Günlükleri (`journalctl`) Penceresi | `.kit-window`, `.kit-card`, `inline_banner` | `progress.py` / `prepare_dialog(independent=True)` | Monospace log görüntüleyici (`Gtk.TextView` + `ScrolledWindow`) için mevcut GTK widget'ı `.kit-card` içinde kullanılır. |
| **Çalışma Ortamı Profilleri** — Profil Listesi ve Detay Kartları | `page_header`, `info_row`, `.kit-card`, `empty_state` | `installed_view.py`, `app_details_dialog.py` | Mevcut bileşenler yeterli. |
| **Çalışma Ortamı Profilleri** — Karşılaştırma (Diff) & Uyumluluk Kontrolü | `inline_banner(role="warning"\|"info")`, `info_row`, `status_label` | `InstalledViewMixin` / `packages_view.py` | İki sütunlu karşılaştırma satırı (`DiffRow`: Anahtar, Mevcut Değer, Profil Değeri, Durum) için `info_row` genişletmesi önerilir. |
| **Çalışma Ortamı Profilleri** — Geri Alma & Bildirim | `inline_banner(action_label="Geri Al", ...)` | `ToastHost` (`toast.py`) | Non-modal geri alma için `ToastHost` benzeri `toast_banner` bileşeni UI Kit kurallarına uygun olarak eklenebilir. |
| **Ayarlar Penceresi** (Tema: Sistem/Açık/Koyu, Ölçek: %90-%125, Dil) | `theme.build_css(..., scale=...)`, `_detect_system_dark()` | `settings_view.py` (`ComboBoxText`, `CheckButton`) | `Gio.Settings("org.gnome.desktop.interface")` `color-scheme` değişim sinyaline (`changed`) bağlanarak canlı sistem teması takibi sağlanır. |

---

## 5. Önerilen Modüler Kaynak Kod Mimarisi

Mevcut düz dosya yapısı büyümeyi zorlaştırmaktadır. Mevcut giriş noktaları ve sözleşmeler (`main.py`, `layout_store.py`, `autostart.py`) **geriye uyumlu sarmalayıcı (shim)** olarak korunarak aşağıdaki paket mimarisine geçilmelidir:

```text
icon_settings/
├── main.py                      # Giriş noktası (--restore-startup-layout, --watch-desktop korunur)
├── zorin-icon-settings.py       # Geriye uyumlu başlatıcı
├── layout_store.py              # Geriye uyumlu shim -> studio.desktop.layout_store
├── autostart.py                 # Geriye uyumlu shim -> studio.startup.studio_autostart
├── studio/
│   ├── __init__.py
│   ├── constants.py             # Uygulama sabitleri, şema yolları
│   ├── i18n.py                  # TR / EN çeviri kataloğu
│   ├── preferences.py           # system/dark/light tema, 90/100/110/125 ölçek, dil, startup_layout_key
│   ├── core/
│   │   ├── atomic_io.py         # Atomik dosya/JSON yazımı (tempfile + fsync + chmod + replace)
│   │   ├── archive_safety.py    # Sınırlı zip/tar açma ve yol doğrulama (MIT, sıfırdan)
│   │   ├── command_runner.py    # Tekil subprocess + flatpak-spawn --host köprüsü
│   │   ├── history.py           # İşlem geçmişi ve geri alma (rollback) anlık görüntüleri
│   │   └── app_inventory.py     # SourceDock uyumlu (schema: 1) hafif uygulama envanteri okuyucu/aktarıcı
│   ├── desktop/
│   │   ├── icon_settings.py     # Mevcut backend.py (IconSettingsBackend, SessionState)
│   │   ├── desktop_entries.py   # Mevcut DesktopEntryStore
│   │   ├── desktop_layouts.py   # Mevcut DesktopLayoutService
│   │   ├── layout_store.py      # Mevcut LayoutStore (atomik yazıma geçirilmiş)
│   │   └── desktop_watcher.py   # DesktopWatcher (PID/flock + profil duraklatma kilidi)
│   ├── startup/
│   │   ├── studio_autostart.py  # Mevcut AutostartManager & WatcherAutostartManager
│   │   ├── xdg_autostart.py     # Genel ~/.config/autostart ve /etc/xdg/autostart yönetimi
│   │   ├── systemd_user.py      # systemctl --user servis & timer yönetimi + salt-okunur sistem birimleri
│   │   ├── process_metrics.py   # /proc/<pid> ve MainPID üzerinden süreç eşleştirme, CPU% ve RAM (RSS)
│   │   ├── journal_reader.py    # journalctl --user -u <unit> salt-okunur günlük okuyucu
│   │   └── diagnostics.py       # Bozuk Exec/symlink ve yinelenen başlangıç girdisi tespiti
│   ├── profiles/
│   │   ├── schema.py            # Profil JSON/arşiv şeması (version: 1) ve doğrulama
│   │   ├── collectors.py        # GNOME ayarları, kısayollar, düzenler, başlangıç, eklentiler, Zorin araçları
│   │   ├── diff.py              # Profil karşılaştırma (eklenen/değişen/uyumsuz/riskli öğeler)
│   │   ├── compatibility.py     # Dağıtım, masaüstü ortamı, şema ve eklenti uyumluluk kontrolü
│   │   ├── exporter.py          # Seçmeli dışa aktarma (JSON / güvenli tar.gz-zip paketi)
│   │   └── applier.py           # Kademeli uygulama, otomatik yedekleme ve rollback
│   └── ui/
│       ├── theme_bridge.py      # zorin_ui.gtk3.theme.build_css + sistem teması izleme
│       ├── main_window.py       # HeaderBar + Sidebar + Gtk.Stack/Notebook kabuğu
│       ├── common.py            # İkon, erişilebilirlik, dialog hazırlama yardımcıları
│       ├── pages/
│       │   ├── icon_settings_page.py
│       │   ├── launchers_page.py
│       │   ├── layouts_page.py
│       │   ├── startup_manager_page.py
│       │   └── profiles_page.py
│       └── dialogs/
│           ├── settings_dialog.py
│           ├── journal_dialog.py
│           └── profile_diff_dialog.py
├── tests/                       # Yeni eklenecek birim, sözleşme ve GTK smoke testleri
└── docs/
    └── EXTENSION_PLAN.md
```

### Modül Davranış Özeti

- **Başlangıç ve Arka Plan Yöneticisi**:
  - XDG autostart (`~/.config/autostart`, `/etc/xdg/autostart` salt-okunur kaynak olarak `Hidden=true` ile kullanıcı düzeyinde ezme), `systemctl --user list-unit-files` ve `list-units --type=service,timer --all --output=json` ile kullanıcı servis/timer'ları.
  - Sistem servisleri (`systemctl --system`) ilk aşamada yalnızca salt okunur listelenir; başlat/durdur/etkinleştir butonları gizli veya kilitli olur.
  - Süreç eşleştirmesi: `Exec=` ikili adı veya `systemctl --user show -p MainPID,ExecMainPID` üzerinden `/proc/<pid>/stat` ve `/proc/<pid>/status` (`VmRSS`) okunarak ek kök yetkisi olmadan anlık CPU/RAM gösterilir.
  - Bozuk/yinelenen tespit: Var olmayan `Exec=` ikilisi, kırık sembolik bağ, aynı `Exec=` veya masaüstü kimliğine sahip birden fazla etkin autostart girdisi `ApplicationIssue` benzeri uyarılarla işaretlenir.
  - SourceDock kurulu ise (`shutil.which("sourcedock")` veya `~/.cache/sourcedock/installed-applications.json` mevcutsa) uygulama ikonları ve paket eşleştirmeleri zenginleştirilir; kurulu değilse `studio.core.app_inventory` bağımsız çalışır.
- **Çalışma Ortamı Profilleri**:
  - Seçmeli kategoriler: (1) GNOME ayarları (izin verilen `gsettings` şema/anahtar beyaz listesi), (2) Klavye kısayolları (`org.gnome.desktop.wm.keybindings`, `org.gnome.settings-daemon.plugins.media-keys` + özel kısayollar), (3) Masaüstü yerleşimleri (`LayoutStore`), (4) Başlangıç tercihleri, (5) GNOME eklentileri (`enabled-extensions` + kurulu UUID listesi), (6) Kullanıcı servis tercihleri (yalnızca kayıt ve durum), (7) SourceDock uyumlu uygulama envanteri (`schema: 1`), (8) Kendi Zorin araçlarımızın seçmeli ayar yedekleri (`zorin-icon-settings`, `sourcedock`, `zclone` yapılandırma dizinleri — parolalar/önbellekler hariç).
  - İçe aktarmadan önce mutlaka `compatibility.py` + `diff.py` çalışır; kullanıcı tam farkı görüp kategori/öğe bazında onay verir.

---

## 6. Güvenlik ve Ayrıcalık Sınırları

1. **Sözleşme ve CLI Koruması**:
   - `layout_store.py` (`LayoutStore`, `LayoutRecord`, `~/.local/share/zorin-desktop-studio/layouts.json` yapısı) ve `autostart.py` (`AutostartManager`, `WatcherAutostartManager`) arayüzleri ve dosya adları değişmez.
   - `main.py --restore-startup-layout` ve `main.py --watch-desktop` parametreleri ve çıkış kodları birebir korunur.
2. **Ayrıcalık Sınırı (En Az Yetki İlkesi)**:
   - Yeni modüllerin **hiçbiri** `sudo`, `pkexec` veya root yetkisi istemez. Tüm işlemler `$HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME` ve `systemd --user` kapsamında kalır.
   - Sistem servisleri (`/etc/systemd/system`, `/usr/lib/systemd/system`) ilk aşamada tamamen **salt okunurdur**.
3. **Profil İçe Aktarma Güvenliği**:
   - Profil içe aktarma sırasında **asla** keyfi `Exec=` komutu çalıştırılmaz, yeni autostart komutu otomatik tetiklenmez ve `systemd --user enable/start` otomatik çağrılmaz.
   - `gsettings` anahtarları yalnızca önceden tanımlı güvenli şema/anahtar beyaz listesi üzerinden uygulanır; yol içeren ayarlar (`picture-uri` vb.) doğrulanır.
   - Arşiv açmada (`studio/core/archive_safety.py`): mutlak yol, `..`, ters eğik çizgi, sembolik bağ, özel dosya reddedilir; üye sayısı, tekil dosya boyutu, toplam boyut ve sıkıştırma oranı sınırlandırılır.
4. **Atomik Yazma, Yedekleme ve Geri Alma**:
   - Tüm JSON ve `.desktop` yazımları aynı dizinde geçici dosya (`NamedTemporaryFile` + `flush` + `os.fsync` + `replace`) ile atomik yapılır; yarıda kesilen yazımlarda mevcut dosya bozulmaz.
   - Profil uygulamadan önce `rollback_store` etkilenen mevcut değerlerin ve dosyaların anlık yedeğini alır; mevcut kullanıcı değişiklikleri sessizce silinmez veya üzerine yazılmaz.
5. **Watcher Çoklu Örnek ve Profil Geri Yükleme Yarış Durumları**:
   - **Sorun 1 (Çoklu Watcher)**: İki `DesktopWatcher` örneği aynı anda çalışırsa `gio set` ve `pkill -f ding.js` döngüye girebilir. **Çözüm**: `$XDG_RUNTIME_DIR/zorin-desktop-studio-watcher.lock` üzerinde `fcntl.flock(..., LOCK_EX | LOCK_NB)` tekil örnek kilidi.
   - **Sorun 2 (Profil Geri Yükleme Yarışı)**: Profil içe aktarımı masaüstü `.desktop` dosyalarını veya `layouts.json`'ı güncellerken arka plandaki `DesktopWatcher` 3 saniyelik debounce ile eski düzeni geri yazabilir. **Çözüm**: Profil uygulayıcısı `$XDG_RUNTIME_DIR/zorin-desktop-studio-watcher.pause` (veya zaman damgalı kilit dosyası) bırakır; `DesktopWatcher._apply_layout` bu kilit aktifken erteleme/atlama yapar ve işlem sonunda güncel düzenle senkronize olur.

---

## 7. Test ve Regresyon Planı

Desktop Studio'da şu an hiç test olmadığı için `tests/` dizini ve CI iş akışı (`.github/workflows/ci.yml`) sıfırdan kurulmalıdır:

1. **Birim ve Güvenlik Testleri (`pytest` / `unittest`, headless)**:
   - `test_layout_store_contract.py`: Mevcut `layouts.json` okuma/yazma, slug çakışması, atomik yazma kesintisi simülasyonu.
   - `test_autostart_contract.py`: `AutostartManager` ve `WatcherAutostartManager` dosya yolları, `Exec=` üretimi, XDG autostart açma/kapama (`Hidden=true`), bozuk/yinelenen girdi tespiti.
   - `test_systemd_user.py`: Sahte `systemctl --user` / `journalctl --user` JSON çıktılarıyla servis/timer ayrıştırma, sistem birimlerinin salt okunur kaldığının doğrulanması.
   - `test_archive_safety.py`: Zip-slip (`../`), sembolik bağ, aşırı boyut ve sıkıştırma bombası reddi.
   - `test_profile_diff_and_rollback.py`: Profil dışa/içe aktarma, diff üretimi, uyumsuz şema/dağıtım reddi, geri alma doğrulaması, içe aktarmada komut çalıştırılmadığının doğrulanması.
   - `test_app_inventory_contract.py`: SourceDock `schema: 1` JSON dışa aktarım uyumluluğu ve SourceDock yokken bağımsız çalışma.
   - `test_watcher_locking.py`: Çoklu `DesktopWatcher` kilidi ve profil geri yükleme sırasındaki duraklatma yarışı.
2. **GTK3 UI Smoke ve Erişilebilirlik Testleri (`xvfb-run` + `openbox`)**:
   - `zorin-ui-kit` `desktop-studio` markası ile açık, koyu ve sistem teması yüklemesi.
   - `%100` ve `%125` metin ölçeğinde `800×600`, `1024×768` ve `1366×768` pencere boyutlarında taşma/kırpılma kontrolü.
   - Klavye odak sırası, ikon-only düğmelerde `tooltip` ve `accessible.set_name()` doğrulaması.
3. **Statik Analiz**:
   - SourceDock `pyproject.toml` içindeki `ruff` kural seti (`E9`, `F63`, `F7`, `F82`, `B`, `S`) Desktop Studio'ya da uyarlanmalıdır.

---

## 8. Debian ve Flatpak Paketleme Gereksinimleri

### 8.1 Debian (`.deb` — `build_deb.sh`)

- `build_deb.sh` şu an kök dizindeki `.py` dosyalarını tek tek `install -m 644` ile kopyalamaktadır; yeni `studio/` paket ağacı `cp -r` (veya modül listesi) ile `/usr/lib/zorin-icon-settings/studio/` altına kopyalanmalıdır (`__pycache__` hariç).
- `DEBIAN/control` bağımlılıkları:
  - Mevcut: `python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-glib-2.0`
  - Eklenecek: `python3-zorin-ui-kit-gtk3 (>= 0.4.1)` (APT deposunda yoksa `.deb` derleme aşamasında wheel/kaynak içi fallback veya metapackage dokümantasyonu belirtilmeli).
  - İsteğe bağlı (`Recommends`/`Suggests`): `systemd` (`systemctl --user` / `journalctl --user`), `sourcedock` (opsiyonel entegrasyon için).
- `DEBIAN/postinst` ve `/usr/bin/zorin-icon-settings` başlatıcısı mevcut sözleşmeyi korumalıdır.

### 8.2 Flatpak (`packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.json`)

- `build-commands` güncellenerek `studio/` paket ağacı `/app/share/zorin-desktop-studio/studio/` altına kurulmalıdır.
- `zorin-ui-kit` çevrimdışı/Flathub derlemesi için manifest içine ek Python modülü (veya tarball kaynağı) olarak tanımlanmalıdır.
- **Sandbox İzinleri ve Kısıtlar**:
  - Mevcut `--filesystem=home` ve `--talk-name=org.freedesktop.Flatpak` (`flatpak-spawn --host`) korunur.
  - `systemctl --user`, `journalctl --user`, `dconf`/`gsettings`, `/etc/xdg/autostart` ve `/proc` süreç bilgisi Flatpak sandbox'ında doğrudan görünmeyebilir; bu nedenle `studio/core/command_runner.py` üzerinden `flatpak-spawn --host` köprüsü kullanılmalı ve `flatpak-spawn` kullanılamayan kısıtlı ortamlarda kullanıcıya net `inline_banner` uyarısı gösterilmelidir.
- `com.github.aliafacan.ZorinDesktopStudio.metainfo.xml` içindeki `<releases>` ve ekran görüntüleri yeni modüllerle güncellenmelidir.

---

## 9. Aşamalı Geliştirme Planı

- **Faz 0 – Temizlik, Lisans ve Test Altyapısı**:
  - Depo köküne `MIT` `LICENSE` eklenmesi; commit edilmemiş `applications.py` taslağının paket yöneticisi kodlarından arındırılarak `app_inventory` kapsamına daraltılması veya ayrıştırılması.
  - `tests/` dizini, `pyproject.toml` (`ruff` + `pytest`) ve CI iş akışının kurulması; mevcut `layout_store`, `autostart`, `desktop_entries` ve `desktop_watcher` için regresyon testlerinin yazılması.
- **Faz 1 – Çekirdek Altyapı ve UI Kit Entegrasyonu**:
  - `studio/` paket yapısına geçiş ve geriye uyumlu shim'lerin (`layout_store.py`, `autostart.py`, `main.py`) doğrulanması.
  - `studio/core/atomic_io.py`, `archive_safety.py`, `command_runner.py`, `history.py` modüllerinin geliştirilmesi.
  - `zorin-ui-kit` (`brand="desktop-studio"`) GTK3 tema köprüsü, sistem teması (`system`/`dark`/`light`), ölçek (`90`/`100`/`110`/`125`), `HeaderBar` + daraltılabilir sol menü kabuğunun kurulması.
  - `DesktopWatcher` çoklu örnek kilidi ve profil duraklatma mekanizmasının eklenmesi.
- **Faz 2 – Başlangıç ve Arka Plan Yöneticisi Modülü**:
  - `xdg_autostart.py`, `systemd_user.py`, `process_metrics.py`, `journal_reader.py`, `diagnostics.py` arka plan modüllerinin yazılması ve birim testlerinin tamamlanması.
  - `startup_manager_page.py` ve `journal_dialog.py` ekranlarının UI Kit bileşenleriyle (`page_header`, `inline_banner`, `empty_state`, `info_row`, `.filter-chip`) oluşturulması.
  - Sistem servislerinin salt okunur kalmasının ve bozuk/yinelenen girdi tespitinin doğrulanması.
- **Faz 3 – Çalışma Ortamı Profilleri Modülü**:
  - `profiles/schema.py`, `collectors.py`, `diff.py`, `compatibility.py`, `exporter.py`, `applier.py` ve geri alma (`history.py`) altyapısının yazılması.
  - SourceDock uyumlu (`schema: 1`) uygulama envanteri dışa/içe aktarma köprüsünün ve seçmeli Zorin araç ayar yedeklerinin entegre edilmesi (SourceDock olmadan bağımsız çalışma testi dahil).
  - `profiles_page.py` ve `profile_diff_dialog.py` ekranlarının oluşturulması.
- **Faz 4 – Paketleme, Regresyon ve Yayın Kapısı**:
  - `build_deb.sh` ve Flatpak manifestinin güncellenmesi; `.deb` ve yerel Flatpak derleme testleri.
  - `xvfb-run` + `openbox` ile `800×600`, `1024×768`, `1366×768` ve `%100`/`%125` ölçeklerde açık/koyu/sistem tema görsel ve erişilebilirlik doğrulaması.
  - Mevcut kayıtlı düzenler, `--restore-startup-layout` ve `--watch-desktop` için uçtan uca regresyon kontrolü.
