<p align="center">
  <img src="assets/zorin-desktop-studio.svg" alt="Desktop Studio Logosu" width="88" />
</p>

<h1 align="center">Desktop Studio</h1>

<p align="center">
  GNOME ve Ubuntu tabanlı Linux dağıtımları için geliştirilen açık kaynak masaüstü özelleştirme ve sistem yönetim merkezi.
</p>

<p align="center">
  <a href="https://github.com/aliafacan/zorin-desktop-studio/actions/workflows/ci.yml">
    <img src="https://github.com/aliafacan/zorin-desktop-studio/actions/workflows/ci.yml/badge.svg?branch=feat/v3-ui-reference-redesign" alt="CI Durumu" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/Lisans-MIT-blue.svg" alt="MIT Lisansı" />
  </a>
  <a href="https://github.com/aliafacan/zorin-desktop-studio/releases">
    <img src="https://img.shields.io/badge/Son%20Kararl%C4%B1%20S%C3%BCr%C3%BCm-v2.1.0-green.svg" alt="Son Kararlı Sürüm v2.1.0" />
  </a>
  <img src="https://img.shields.io/badge/S%C4%B1radaki-v3.0.0--rc-orange.svg" alt="v3.0.0 Release Candidate" />
</p>

<p align="center">
  <a href="README.md">English Documentation</a>
</p>

---

## Ekran Görüntüleri

| Genel Bakış (Açık) | Sistem Bilgileri (Açık) |
|---|---|
| ![Genel Bakış](docs/screenshots/overview_light.png) | ![Sistem Bilgileri](docs/screenshots/system_information_light.png) |

| GNOME Eklentileri (Koyu) | Güç Yönetimi (Koyu) |
|---|---|
| ![GNOME Eklentileri](docs/screenshots/extensions_dark.png) | ![Güç Yönetimi](docs/screenshots/power_dark.png) |

| Masaüstü Ayarları (Açık) | Flatpak İzinleri (Açık) |
|---|---|
| ![Masaüstü Ayarları](docs/screenshots/desktop_settings_light.png) | ![Flatpak İzinleri](docs/screenshots/permissions_light.png) |

## Özellikler

Desktop Studio başlangıçta Zorin OS için geliştirildi; Zorin entegrasyonlarını
korurken gerçek yetenek algılama üzerinden Linux GNOME sistemlerine genişler.
Bağımsız MIT lisanslı bir projedir; paket yönetimi ayrı SourceDock uygulamasına
aittir.

- **Genel Bakış ve Navigasyon:** Paket içi **Zorin UI Kit** (`core`, `gtk3`, `_tokens`) ile oluşturulmuş daraltılabilir yan menü, canlı özet kartları ve işlem geçmişi.
- **Masaüstü Özelleştirme:**
  - Masaüstü simge boyut/aralık ayarları, `.desktop` kısayol düzenleyici ve yerleşim yedekleme/geri yükleme.
  - **Gelişmiş Masaüstü Ayarları:** Şema, anahtar, tür, aralık ve yazılabilirlik doğrulamalı GSettings kontrolleri.
  - **GNOME Eklenti Yöneticisi:** Kullanıcı ve sistem eklentileri, GNOME Shell sürüm uyumluluğu, çakışma uyarıları ve atomik arşiv kurulumu.
  - **Kilit Ekranı:** Tema ve yönetilen kilit ekranı güç seçenekleri uygulama Ayarları altında gruplanır; uygulama/paket yönetimi SourceDock'a bırakılır.
- **Sistem ve Tanılama:**
  - **Sistem ve Donanım Bilgileri:** İşletim sistemi, CPU, RAM/Swap/zram, çoklu GPU (`nvidia-smi` güvenli fallback), depolama, batarya sağlığı ve anonimleştirilmiş rapor dışa aktarımı.
  - **Uygulamalar, Başlangıç ve Kullanıcı Servisleri:** İhtiyaç anında yüklenen salt-okunur uygulama envanteri, XDG başlangıç girdileri ve `systemd --user` yönetimi. Paket işlemleri SourceDock'a aittir.
  - **Flatpak Uygulama İzinleri:** Manifest vs `--user` override ayrımı, riskli izin uyarıları ve onaylı izin yönetimi.
  - **Güç Yönetimi:** Hazırda bekletme tanılaması, güç profilleri (`power-profiles-daemon` / TLP korumalı) ve uyku zamanlayıcıları. *(Ayrıcalıklı GRUB/initramfs yazma işlemleri güvenlik nedeniyle v3.0.0-rc sürümünde devre dışıdır.)*
  - **Kilit Ekranı:** GNOME modundaki tema kaynaklarını dinamik algılama, JSON yedekleme/geri yükleme ve ayrı yönetilen `lock-power@aliafacan.dev` kullanıcı eklentisi. Sistem eklentileri değiştirilmez.
  - **Sistem Bakımı ve Tanılama:** Yapay puanlama olmadan gerçek sağlık kontrolleri ve onaylı önbellek temizliği.
- **Çalışma Alanı Profilleri (`.zdsprofile`):** Taşınabilir profil yedekleme, diff önizleme, write-ahead rollback ve çökme kurtarma.
- **SourceDock Entegrasyonu:** MIT vs GPL-3.0 sınırını koruyan sürümlendirilmiş CLI/JSON sözleşmesi (`contract_version: 2`, [docs/INTEGRATION.md](docs/INTEGRATION.md)).

## Kurulum ve Test

```bash
git clone https://github.com/aliafacan/zorin-desktop-studio.git
cd zorin-desktop-studio
python3 main.py
```

Testler ve `.deb` paketi:

```bash
python3 -m compileall -q main.py ui.py studio tests
xvfb-run -a env PYTHONPATH=.:vendor:/usr/lib/python3/dist-packages pytest -v tests/
bash build_deb.sh
```

## Bilinen Sınırlamalar

- `v3.0.0` henüz Release Candidate (`v3.0.0-rc`) aşamasındadır; son kararlı sürüm `v2.1.0`'dır.
- Yerel doğrulamada mevcut test paketi **144 test** geçmiştir; gerçek GNOME oturumu QA'sı ayrıca gereklidir.
- Flatpak manifesti hazırlanmıştır ancak `flatpak-builder` derlemesi henüz CI'da doğrulanmamıştır.
- GRUB/initramfs yazma işlemleri kök sahipli yedekleme altyapısı eklenene kadar RC'de salt okunur moda alınmıştır.

## Disk Sağlığı Merkezi

Desktop Studio fiziksel diskleri listeleyebilir, gerçek SMART/NVMe sağlık verilerini
sunabilir, ölçüm geçmişini yerel olarak tutabilir ve kimlikleri varsayılan olarak
maskelenmiş raporlar dışa aktarabilir. İzleme ve bildirimler isteğe bağlıdır ve
varsayılan olarak kapalıdır. Veri kaynakları ve erişim davranışı için
[Disk Sağlığı kılavuzuna](docs/USER_GUIDE.md#disk-health) bakın.
