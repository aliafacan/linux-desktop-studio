# Zorin Desktop Studio v3.0.0 — Comprehensive Development, Security, Architecture and Release Preparation

## Faz İlerleme Takibi

- [x] **Faz 0** — Teknik denetim (`docs/TECHNICAL_AUDIT.md`) ve `feat/v3-production-readiness` branch kurulumu
- [x] **Faz 1** — Çekirdek mimari (`studio/core/commands.py`, `studio/core/capabilities.py`)
- [x] **Faz 2** — Deterministik UI Kit paketleme (`vendor/zorin_ui`, `build_deb.sh`, Flatpak)
- [x] **Faz 3** — P0 güvenlik sıkılaştırmaları (Power rollback allowlist, Extension zip sınırları, Profile pre-apply rollback & crash recovery)
- [x] **Faz 4** — Genel GNOME Eklenti Yöneticisi (`studio/extensions/` + `studio/ui/pages/extensions_page.py`)
- [x] **Faz 5** — Sistem ve Donanım Bilgisi modülü (`studio/system_info/` + `studio/ui/pages/system_information_page.py`)
- [x] **Faz 6** — Gelişmiş Masaüstü Ayarları (`studio/desktop_settings/` + `studio/ui/pages/desktop_settings_page.py`)
- [x] **Faz 7** — Güç Yönetimi tamamlama (`studio/power/profiles_sleep.py` + `studio/ui/pages/power_page.py`)
- [x] **Faz 8** — Çalışma Alanı Profilleri iyileştirmeleri (`apply_extensions` + `.pending_restore.json` UI kurtarma)
- [x] **Faz 9** — SourceDock entegrasyonu (`contract_version: 2`, `--app-id`, UI yönlendirmeleri)
- [x] **Faz 10** — Flatpak İzin Yöneticisi (`studio/permissions/` + `studio/ui/pages/permissions_page.py`)
- [x] **Faz 11** — Sistem Bakım & Temizlik (`studio/maintenance/` + `studio/ui/pages/maintenance_page.py`)
- [x] **Faz 12** — Gelişmiş Tanılama (`diagnostics_page.py`)
- [x] **Faz 13** — Performans & Önbellek iyileştirmeleri (asenkron worker + TTL cache)
- [x] **Faz 14–15** — i18n eksiksizliği & Kapsamlı UI/Backend Test Süiti (`86/86` pytest)
- [x] **Faz 16–18** — CI/CD, Temiz Ortam Paketleme & Açık Kaynak Dokümantasyonu (`README`, `AGENTS.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CONTRIBUTING`, `THIRD_PARTY_NOTICES`)
- [x] **Faz 19–21** — Görsel QA Ekran Görüntüleri (`artifacts/screenshots/v3-ui/`) & Sürüm Hazırlığı (`v3.0.0`)

## 1. Proje bağlamı ve temel hedef

Repository:

https://github.com/aliafacan/zorin-desktop-studio

Mevcut geliştirme branch'i:

`feat/extension-faz0-1`

Kararlı branch:

`main`

Son yayınlanan kararlı sürüm:

`v2.1.0`

Hedef sürüm:

`v3.0.0`

Zorin Desktop Studio, başlangıçta Zorin OS masaüstü simgelerini, kısayollarını ve masaüstü yerleşimlerini yönetmek amacıyla geliştirilen Python ve GTK3 tabanlı bir uygulamadır.

Mevcut geliştirme branch'inde uygulama kapsamlı bir Linux masaüstü ve sistem yönetim merkezine dönüştürülmeye başlanmıştır.

Bu geliştirme çalışmasının temel amacı:

- Mevcut özellikleri korumak ve iyileştirmek.
- Eksik veya yarım kalmış modülleri tamamlamak.
- Güvenlik ve sistem kararlılığı sorunlarını gidermek.
- Uygulamayı modüler ve sürdürülebilir bir mimariye kavuşturmak.
- SourceDock ve Zorin UI Kit ile entegrasyonunu güçlendirmek.
- Yeni, gerçekten faydalı sistem yönetimi özellikleri kazandırmak.
- Temiz kurulum, yükseltme ve paketleme süreçlerini doğrulamak.
- Uluslararası kullanıcıların ve geliştiricilerin inceleyebileceği profesyonel bir açık kaynak projesi oluşturmak.
- GitHub üzerinden yayınlanabilecek, teknik portföy niteliğinde kararlı bir v3.0.0 sürümü hazırlamak.

Proje açık kaynak yazılım geliştirme, Linux sistem entegrasyonu, masaüstü uygulamaları, yazılım mimarisi ve sürdürülebilir mühendislik becerilerini temsil edecek seviyede olmalıdır.

Sadece görsel olarak tamamlanmış görünen bir uygulama yeterli değildir.

---

## 2. Kesin kapsam sınırları

Daha önce planlanan GNOME masaüstünü yeniden tasarlama ve bağımsız GNOME görünümü oluşturma çalışmaları askıya alınmıştır.

Bu nedenle:

- Yeni bir GNOME Shell geliştirme.
- Yeni bir başlat menüsü geliştirme.
- Yeni bir görev çubuğu geliştirme.
- Zorin OS masaüstü görünümünü yeniden oluşturma.
- Ubuntu'yu zorunlu olarak Zorin görünümüne dönüştürme.
- SourceDock Menu gibi bağımsız projelerin kaynak kodlarını Desktop Studio içerisine taşıma.
- GNOME Shell'in mevcut davranışlarını zorla değiştirme.
- Kullanıcının mevcut masaüstü düzenini varsayılan olarak değiştirme.

Bunların hiçbirini yapma.

Desktop Studio bir masaüstü ortamı değil, mevcut Linux masaüstünü ve sistem bileşenlerini yönetmeye yarayan bağımsız bir yönetim merkezidir.

Mevcut GNOME eklentilerini yönetmek, mevcut masaüstü ayarlarını değiştirmek ve isteğe bağlı yapılandırma seçenekleri sunmak kapsam dahilindedir.

Kullanıcının sisteminde açık onay alınmadan herhangi bir kalıcı sistem değişikliği yapılmamalıdır.

---

## 3. Çalışma yöntemi ve Git güvenliği

Herhangi bir değişiklik yapmadan önce:

1. Mevcut çalışma dizinini incele.
2. `git status`, branch bilgileri, commit geçmişi ve remote yapılandırmasını kontrol et.
3. Yerel değişiklikleri tespit et.
4. Kullanıcının commit edilmemiş çalışmalarını silme veya üzerine yazma.
5. Mevcut `main` ve `feat/extension-faz0-1` branch'lerini karşılaştır.
6. Mevcut kaynak kodu ve dokümantasyonu kapsamlı biçimde incele.
7. İlgili yerel SourceDock ve Zorin UI Kit depolarını tespit et.
8. Mevcut bağımlılıkları, sürümleri ve entegrasyon sözleşmelerini belirle.

Gerekliyse mevcut çalışma durumunu güvenli bir checkpoint ile koru. Checkpoint içerisine gizli bilgiler, kişisel yapılandırmalar, kimlik bilgileri veya üretilmiş büyük dosyalar ekleme.

Geliştirmeler için mevcut branch üzerinden uygun bir feature branch oluşturabilirsin:

`feat/v3-production-readiness`

Ancak mevcut geliştirme branch'indeki çalışmalar kaybolmamalıdır.

Aşağıdaki işlemler yasaktır:

- `git reset --hard` ile kullanıcı değişikliklerini silmek.
- Kontrolsüz `git clean`.
- Force push.
- Mevcut commit geçmişini izinsiz yeniden yazmak.
- Doğrulanmamış geliştirmeleri doğrudan `main` branch'ine birleştirmek.
- Kullanıcı onayı olmadan GitHub Release yayınlamak.
- Kullanıcı onayı olmadan depoları public hâle getirmek.

Her faz tamamlandığında anlamlı bir commit oluştur.

Örnek commit biçimleri:

- `fix(security): restrict privileged power configuration operations`
- `refactor(core): introduce shared command execution service`
- `feat(extensions): add GNOME extension management`
- `test(profiles): cover interrupted restore recovery`
- `docs(readme): document desktop studio v3 architecture`

Git geçmişi yapılan mühendislik çalışmasını anlaşılır şekilde yansıtmalıdır.

---

## 4. Faz 0 — Kapsamlı mevcut durum analizi

Öncelikle tüm mevcut modülleri incele.

Özellikle:

- `main.py`
- `ui.py`
- `backend.py`
- `applications.py`
- `autostart.py`
- `desktop_entries.py`
- `desktop_layouts.py`
- `desktop_watcher.py`
- `layout_store.py`
- `preferences.py`
- `theme.py`
- `i18n.py`
- `studio/core/`
- `studio/desktop/`
- `studio/startup/`
- `studio/profiles/`
- `studio/power/`
- `studio/ui/`
- `tests/`
- `packaging/`
- `.github/workflows/`
- `docs/`
- `build_deb.sh`
- `pyproject.toml`

Mevcut dokümantasyonun uygulamanın gerçek durumuyla tutarlı olduğunu varsayma.

Özellikle şu belgelerdeki iddiaları kaynak kod ve testlerle karşılaştır:

- `docs/ARCHITECTURE.md`
- `docs/EXTENSION_PLAN.md`
- `docs/REQUIREMENTS_AUDIT.md`
- `docs/PROGRESS.md`
- `docs/SECURITY.md`
- `docs/INTEGRATION.md`
- `docs/POWER_MANAGEMENT.md`
- `docs/UI_REVIEW.md`
- `docs/RELEASE_CHECKLIST.md`
- `CHANGELOG.md`

Aşağıdaki durumları belirle:

- Tamamlanmış özellikler.
- Yarım kalmış özellikler.
- UI'da bulunup backend'i eksik olan özellikler.
- Backend'de bulunup UI'ya bağlanmamış özellikler.
- Tekrarlanan kodlar.
- Kullanılmayan fonksiyonlar.
- Eski ve çelişkili uygulama yolları.
- Hardcoded sistem yolları.
- Yerel geliştirme ortamına bağımlılıklar.
- Hata yönetimi sorunları.
- Thread güvenliği sorunları.
- Sistem güvenliği riskleri.
- Paketleme problemleri.
- Çeviri eksiklikleri.
- Test kapsamı eksiklikleri.
- Erişilebilirlik problemleri.
- Performans problemleri.

Sonuçları `docs/TECHNICAL_AUDIT.md` dosyasına kaydet.

Her bulgu için:

- Bulgu kimliği.
- İlgili dosya.
- Açıklama.
- Risk seviyesi.
- Önerilen çözüm.
- Uygulama durumu.
- Doğrulama yöntemi.

Risk seviyeleri:

- P0: Yayın engelleyici.
- P1: Yüksek öncelikli.
- P2: Orta öncelikli.
- P3: İyileştirme.

Analiz sonrasında yalnızca rapor hazırlayıp durma. Diğer fazlara geçerek tespit edilen sorunları çöz.

---

## 5. Faz 1 — Mimari iyileştirme

Mevcut modüler `studio/` yapısını koru.

Gereksiz yere sıfırdan mimari oluşturma. Mevcut dosyaları, davranışları ve veri formatlarını mümkün olduğunca koruyarak aşamalı iyileştirme yap.

Hedef mimari yaklaşık olarak şu sorumlulukları içermelidir:

```text
studio/
├── core/
│   ├── commands.py
│   ├── capabilities.py
│   ├── environment.py
│   ├── errors.py
│   ├── atomic_io.py
│   ├── history.py
│   ├── redaction.py
│   ├── validation.py
│   └── logging.py
├── desktop/
├── extensions/
├── startup/
├── services/
├── hardware/
├── diagnostics/
├── power/
├── profiles/
├── permissions/
├── maintenance/
├── integrations/
└── ui/
    ├── components/
    ├── dialogs/
    ├── pages/
    ├── navigation.py
    └── theme_bridge.py
```

Bu yapı zorunlu birebir dosya listesi değildir. Mevcut mimariye ve gerçek ihtiyaçlara göre uyarlama yap.

### 5.1. Katman ayrımı

Aşağıdaki sorumlulukları birbirinden ayır:

- Veri modelleri.
- Sistem bilgisi toplama.
- Sistem komutlarının çalıştırılması.
- İş mantığı.
- Doğrulama.
- Yetkili işlemler.
- Entegrasyonlar.
- UI bileşenleri.
- Kullanıcı tercihleri.
- İşlem geçmişi.
- Hata yönetimi.

UI controller'ları doğrudan karmaşık sistem komutları oluşturmamalıdır.

Backend modülleri mümkün olduğunca GTK bağımsız çalışabilmelidir.

Böylece backend fonksiyonları gerçek grafik oturumu gerektirmeden test edilebilir olmalıdır.

### 5.2. Ortak komut yürütme servisi

Sistem komutları için ortak ve test edilebilir bir komut yürütme katmanı oluştur.

Desteklenmesi gerekenler:

- Argüman listesiyle komut yürütme.
- Timeout.
- Exit code.
- stdout ve stderr.
- Komutun sistemde bulunup bulunmadığının kontrolü.
- Hassas bilgi maskeleme.
- Tutarlı hata modelleri.
- Testlerde mock edilebilir komut çalıştırıcı.
- Kullanıcı iptali gereken işlemlerde güvenli iptal.
- Uzun süren işlemler için asenkron yürütme.

Varsayılan olarak `shell=True` kullanma.

Kullanıcı girdilerini doğrudan shell komutlarına ekleme.

Yetkili komutları normal kullanıcı komutlarından ayır.

### 5.3. Sistem yeteneklerinin belirlenmesi

Ortak bir capability detection sistemi oluştur.

Tespit edilecek bileşenler:

- Linux dağıtımı ve sürümü.
- GNOME Shell sürümü.
- Masaüstü ortamı.
- Wayland veya X11.
- systemd.
- systemd kullanıcı oturumu.
- D-Bus.
- GSettings.
- GNOME Extensions.
- Flatpak.
- APT/dpkg.
- Snap.
- Polkit.
- NVIDIA sürücüleri.
- SourceDock.
- Gerekli yardımcı komutlar.

Bir bileşen bulunamadığında uygulama tamamen çökmemelidir.

Yalnızca ilgili özellik devre dışı kalmalı ve kullanıcıya nedeni açıklanmalıdır.

Uygulama sahte veya tahmini verileri gerçek sistem bilgisi olarak göstermemelidir.

### 5.4. Büyük dosyaların iyileştirilmesi

`ui.py` ve `applications.py` başta olmak üzere büyük dosyaları incele.

Uygun olan kısımları ayrı controller, servis, model veya bileşenlere taşı.

Sırf dosya sayısını artırmak için gereksiz soyutlama oluşturma.

Refactoring sırasında mevcut işlevleri kaybetme.

---

## 6. Faz 2 — Zorin UI Kit entegrasyonu ve bağımlılık yönetimi

Mevcut Desktop Studio uygulamasında kullanılan Zorin UI Kit tasarım altyapısını koru ve geliştir.

Yerel proje klasörlerini inceleyerek gerçek UI Kit deposunu, lisansını, sürümünü ve paketleme yöntemini belirle.

Mevcut `build_deb.sh` içerisinde bulunan:

```bash
UI_KIT_SRC="${ROOT_DIR}/../zorin-ui-kit/src/zorin_ui"
```

yaklaşımı temiz bir sistemde veya GitHub Actions ortamında bağımlılık sorununa neden olabilir.

Bunu kalıcı olarak çöz.

Uygun yöntemleri değerlendir:

- Sürümü sabitlenmiş Python bağımlılığı.
- Sürümü sabitlenmiş Git bağımlılığı.
- Git submodule.
- Lisans ve sürüm bilgileriyle birlikte vendoring.
- Resmî release artifact üzerinden doğrulanmış bağımlılık.

Projenin yapısına en uygun yöntemi seç ve gerekçesini belgele.

Şunları sağla:

- Desktop Studio temiz bir checkout sonrasında kurulabilmeli.
- UI Kit bağımlılığı deterministik olmalı.
- Geliştiricinin kişisel klasör yapısına bağımlı olmamalı.
- GitHub Actions ortamında aynı şekilde çalışmalı.
- `.deb` paketi gerekli UI Kit bileşenlerini doğru biçimde içermeli.
- Lisans bildirimleri korunmalı.
- Eksik bağımlılık sessizce geçilerek bozuk paket üretilmemeli.
- SourceDock'un mevcut UI Kit entegrasyonu bozulmamalı.

UI Kit deposu private veya erişilemez durumdaysa bunu açıkça raporla. Sahte URL veya var olmayan paket oluşturma.

Gerekliyse yerel UI Kit üzerinde uyumlu iyileştirmeler yap; ancak diğer depolarda değişiklik yapmadan önce sorumluluk sınırlarını kontrol et.

Ortak tasarım bileşenleri Desktop Studio içerisinde tekrar tekrar yazılmamalıdır.

---

## 7. Faz 3 — Güvenlik ve hata dayanıklılığı

Bu faz yayın öncesinde tamamlanması gereken en kritik fazdır.

### 7.1. Genel güvenlik ilkeleri

- Uygulamayı tamamen root olarak çalıştırma.
- Minimum yetki prensibini uygula.
- Kullanıcı parolasını loglama, kaydetme veya gereksiz süre boyunca bellekte tutma.
- Sistem değişiklikleri için açık kullanıcı onayı al.
- Hassas bilgileri işlem geçmişinden ve hata raporlarından çıkar.
- Symlink, path traversal, TOCTOU ve race condition risklerini değerlendir.
- Kullanıcı tarafından düzenlenebilen dosyaları güvenilir yönetici talimatları olarak kabul etme.
- Tüm yazma işlemlerinde uygun dosya izinlerini kullan.
- İşlem öncesinde ve sonrasında gerekli doğrulamaları yap.
- Kısmi başarı durumlarını açıkça raporla.

### 7.2. Güç yönetimi güvenliği

Aşağıdaki modülleri ayrıntılı incele:

- `studio/power/advanced_config.py`
- `studio/power/polkit_manager.py`
- `studio/power/extension_manager.py`
- `studio/power/readiness.py`
- `studio/ui/pages/power_page.py`

Mevcut gelişmiş yapılandırma kodunda GRUB ve initramfs işlemleri sırayla uygulanıyor. İlk işlemler başarılı olup sonraki işlem başarısız olduğunda sistem kısmen değiştirilmiş durumda kalabilir.

Bunu düzelt.

Gelişmiş güç yapılandırması için:

1. Mevcut durumu belirle.
2. İşlem planı oluştur.
3. Kullanıcıya değişiklik önizlemesi sun.
4. Gerekli kontrolleri yap.
5. Kalıcı ve doğrulanmış yedek oluştur.
6. Yetkili işlemi uygula.
7. Sonucu doğrula.
8. Başarısızlık durumunda güvenli geri alma mekanizmasını çalıştır.
9. Geri alma başarısız olursa kurtarma talimatı göster.

Yedek manifestleri güvenli kabul edilmemelidir.

Kullanıcı dizinindeki JSON dosyasından alınan keyfî kaynak veya hedef yollarını root yetkili `install`, `rm` veya benzeri komutlara aktarma.

Yetkili helper tasarımı gerekiyorsa:

- İzin verilen operasyonları sabitle.
- Sistem hedeflerini allowlist ile sınırla.
- Dosya içeriğini ve argümanlarını doğrula.
- Sistem işlemleri için güvenilir sınırlar oluştur.
- Root tarafından yönetilen helper ve politika dosyalarını doğru izinlerle paketle.
- Kullanıcı tarafından yazılabilen Python dosyalarını root olarak çalıştırma.

Özellikle `/etc/default/grub`, `/etc/initramfs-tools/conf.d/resume` ve ilgili Polkit kuralı dışında keyfî sistem dosyalarının değiştirilmesine izin verme.

Rollback işlemlerinin hedefleri sabit ve doğrulanmış olmalıdır.

Geçici dosya ve yedek güvenliğini sağla.

Mevcut Polkit kurallarındaki izinlerin gerçekten gerekli ve yeterince dar kapsamlı olduğunu doğrula.

Güvenlik gereksinimleri karşılanamıyorsa gelişmiş GRUB/initramfs düzenleme özelliğini kararlı sürümde devre dışı bırak; salt okunur tanılama ve güvenli özellikler çalışmaya devam etsin.

### 7.3. Profil geri yükleme güvenliği

Mevcut `.zdsprofile` mimarisini koru.

Özellikle:

- `studio/profiles/archive.py`
- `studio/profiles/schema.py`
- `studio/profiles/restore.py`
- `studio/profiles/rollback.py`
- `studio/profiles/providers/`

dosyalarını incele.

Mevcut restore akışında geri dönüş noktalarının bazı işlemler uygulandıktan sonra oluşturulması risklidir.

Aşağıdaki yapıya geç:

- Preflight.
- Compatibility check.
- Diff preview.
- Selection.
- Persistent rollback snapshot.
- Apply.
- Verification.
- Commit.
- Recovery veya rollback.

Geri dönüş için gereken veriler değişikliklerden önce kalıcı olarak diske yazılmalıdır.

Uygulama işlem ortasında kapanırsa sonraki çalıştırmada yarım kalan işlem tespit edilebilmelidir.

Geri alma mekanizması kendi içinde hata yönetimine sahip olmalıdır.

Tamamen geri alınamayan işlemleri kullanıcıya önceden bildir.

Arşiv güvenliği için mevcut kontrolleri koru ve genişlet:

- Zip bomb.
- Maksimum dosya boyutu.
- Maksimum toplam boyut.
- Dosya sayısı.
- Duplicate entries.
- Symlink.
- Hardlink.
- Path traversal.
- Geçersiz JSON.
- Aşırı derin JSON.
- Geçersiz schema.
- Beklenmeyen dosya tipleri.
- SHA-256 bütünlük kontrolü.

SHA-256 kontrolünün kaynak kimliğini doğrulayan dijital imza olmadığını açıkça belirt.

İçe aktarılan profil otomatik olarak komut çalıştırmamalıdır.

### 7.4. GNOME eklenti arşivi güvenliği

Mevcut Hibernate Status Button eklentisi kurulum sistemini incele.

Arşiv kurulumunda yalnızca `metadata.json` varlığını kontrol etmek yeterli değildir.

Aşağıdakileri ekle:

- Beklenen UUID doğrulaması.
- GNOME Shell sürüm uyumluluğu.
- Arşiv boyutu sınırları.
- Açılmış toplam veri boyutu sınırları.
- Dosya sayısı sınırı.
- Sıkıştırma oranı sınırı.
- Path traversal ve symlink kontrolleri.
- Duplicate entries kontrolü.
- Güvenilir indirme kaynağı doğrulaması.
- HTTPS yönlendirme kontrolü.
- İndirme timeout ve maksimum veri miktarı.
- Başarısız kurulumda önceki sürümün korunması.
- Kurulumdan sonra bütünlük ve durum doğrulaması.

Eklentileri güvenilir kod olarak varsayma. GNOME Shell eklentilerinin kullanıcı oturumu üzerinde geniş yetkilere sahip olabileceğini kullanıcıya açıkla.

---

## 8. Faz 4 — Mevcut özelliklerin eksiksiz tamamlanması

Yeni özelliklere geçmeden önce mevcut modüllerin tamamını test et ve iyileştir.

### 8.1. Masaüstü simge ayarları

Mevcut özellikleri koru:

- Simge boyutu.
- Yatay boşluk.
- Dikey boşluk.
- Canlı önizleme.
- Uygula.
- Varsayılana dön.

Ek olarak:

- Desteklenen Zorin Desktop Icons sürümünü tespit et.
- Uyumsuz sürümlerde güvenli biçimde devre dışı kal.
- Önizleme sırasında gereksiz disk yazımlarını engelle.
- Değişiklik iptal edildiğinde önceki durumu koru.
- İzin hatalarını anlaşılır biçimde göster.

### 8.2. Masaüstü kısayolları

Mevcut `.desktop` düzenleyicisini geliştir.

Desteklenmesi gerekenler:

- Uygulama adı.
- Dosya adı.
- Açıklama.
- Simge.
- Çalıştırılabilir komut.
- Çalışma dizini.
- Terminalde çalıştırma.
- Kısayol oluşturma.
- Düzenleme.
- Silme.
- Kopyalama.
- Geçerli Desktop Entry doğrulaması.
- Bozuk kısayolların tespiti.
- Uygun dosya izinleri.

Freedesktop Desktop Entry Specification davranışlarına uygun hareket et.

Komut alanı shell komutu gibi kontrolsüz çalıştırılmamalıdır.

### 8.3. Masaüstü yerleşimleri

Mevcut Desktop Watcher ve LayoutStore yapısını koru.

İyileştirmeler:

- Birden fazla kayıtlı yerleşim.
- Yerleşim önizlemesi.
- Yerleşim yeniden adlandırma.
- Yerleşim dışa aktarma ve içe aktarma.
- Başlangıçta uygulanacak yerleşim seçimi.
- Watcher durum göstergesi.
- Tek watcher instance.
- Dosya değişikliklerinde debounce.
- Gereksiz tekrar uygulama işlemlerini engelleme.
- Birden fazla monitör için uyumluluk değerlendirmesi.
- Monitör değişikliklerinde güvenli davranış.
- Crash sonrası watcher kilidinin temizlenmesi.
- Geri yükleme sırasında watcher koordinasyonu.

Desteklenmeyen monitör veya masaüstü ortamı davranışlarını tamamlanmış özellik gibi gösterme.

### 8.4. Uygulama envanteri

Mevcut APT, Flatpak, Snap ve Desktop Entry tabanlı envanter sistemini incele.

Desktop Studio'nun amacı uygulama mağazası olmak değildir.

Uygulama envanteri şu amaçlara hizmet etmelidir:

- Kurulu uygulamaları görüntüleme.
- Uygulama kaynağını belirleme.
- Paket ve uygulama sürümü.
- Uygulama kimliği.
- Başlangıç durumu.
- Varsa Flatpak izinleri.
- İlgili kısayollar.
- Uygulama envanterini dışa aktarma.
- SourceDock içerisinde görüntüleme.
- SourceDock üzerinden kaldırma veya güncelleme işlemini başlatma.

Aynı uygulamanın farklı kaynaklardan kurulu sürümlerini yanlış birleştirme.

### 8.5. Başlangıç uygulamaları

XDG Autostart yönetimini kapsamlı biçimde doğrula.

- Kullanıcı başlangıç girdileri.
- Sistem başlangıç girdileri.
- Kullanıcı seviyesinde sistem girdisi override.
- Başlangıç girdisi ekleme.
- Düzenleme.
- Etkinleştirme.
- Devre dışı bırakma.
- Silme.
- Çalışmayan komutların tespiti.
- Tekrarlanan girdilerin tespiti.
- Başlangıç koşulları.
- Gecikmeli başlangıç, yalnızca ilgili ortam destekliyorsa.
- İşlem geçmişi.
- Geri alma.

Sistem başlangıç dosyalarını doğrudan değiştirme.

### 8.6. Systemd kullanıcı servisleri

Mevcut kullanıcı servis ve timer yönetimini geliştir.

- Aktif servisler.
- İnaktif servisler.
- Başarısız servisler.
- Timer birimleri.
- Son çalışma durumu.
- PID.
- Bellek kullanımı.
- CPU kullanımı.
- Başlangıçta çalıştırılma durumu.
- Start, stop, restart.
- Enable, disable.
- İlgili günlükler.
- Unit dosyasını görüntüleme.
- Timer için sonraki çalışma zamanı.

Sistem servisleri varsayılan olarak salt okunur olmalıdır.

Kritik GNOME ve oturum servislerini yanlışlıkla devre dışı bırakmaya karşı koruma sağla.

### 8.7. Sistem tanılama

Mevcut tanılama sistemini genişlet ve düzenle.

- Başarısız kullanıcı servisleri.
- Bozuk başlangıç girdileri.
- Masaüstü eklentisi sorunları.
- Eksik bağımlılıklar.
- Sistem kaynak durumu.
- Wayland/X11 bilgisi.
- SourceDock entegrasyon durumu.
- Desktop Watcher durumu.
- Güç yönetimi hazırlık durumu.
- Son uygulama hataları.

Tanılama sonuçları önem seviyesine göre sınıflandırılmalıdır:

- Bilgi.
- Başarılı.
- Uyarı.
- Hata.
- Doğrulanamadı.

Her tanılama kaydında mümkünse:

- Sorunun açıklaması.
- Tespit edilen durum.
- Olası neden.
- Güvenli çözüm önerisi.
- İlgili yönetim sayfasına geçiş.

Gerçekten ölçülmemiş bir değeri başarılı veya sağlıklı olarak gösterme.

### 8.8. İşlem geçmişi

Tüm önemli kullanıcı işlemleri ortak geçmiş sistemine bağlanmalıdır.

Her kayıt:

- Zaman.
- Kategori.
- İşlem.
- Hedef.
- Durum.
- Güvenli hata açıklaması.
- Varsa geri alma referansı.

Geçmiş arayüzü:

- Kategori filtresi.
- Durum filtresi.
- Arama.
- Tarih sıralaması.
- Ayrıntı görünümü.
- JSON veya CSV dışa aktarma.
- Kullanıcı onayıyla geçmiş temizleme.

Hassas sistem verileri ve kimlik bilgileri dışa aktarılmamalıdır.

---

## 9. Faz 5 — Genel GNOME eklenti yöneticisi

Yeni bir ana modül oluştur:

`GNOME Eklentileri / GNOME Extensions`

Bu özellik Desktop Studio'nun en önemli yeni özelliklerinden biri olacaktır.

Yeni bir GNOME görünümü geliştirmeyeceğiz. Mevcut eklentilerin yönetimini kolaylaştıracağız.

### 9.1. Kurulu eklentiler

Gösterilecek bilgiler:

- Eklenti adı.
- UUID.
- Sürüm.
- Açıklama.
- Etkinlik durumu.
- Uyumluluk durumu.
- Kullanıcı veya sistem eklentisi.
- Kaynak.
- Ayar ekranı bulunup bulunmadığı.
- Hata durumu.
- Varsa güncelleme.

İşlemler:

- Etkinleştir.
- Devre dışı bırak.
- Kullanıcı eklentisini kaldır.
- Eklenti ayarlarını aç.
- Eklenti klasörünü aç.
- Kaynak kod bağlantısını aç.
- Ayrıntıları görüntüle.

Sistem eklentilerini varsayılan olarak salt okunur veya yalnızca güvenli etkinleştirme/devre dışı bırakma işlemlerine açık tut.

### 9.2. Eklenti keşfi

GNOME Extensions ekosistemiyle uyumlu, güvenilir keşif mekanizması araştır ve uygula.

- Eklenti arama.
- GNOME sürümüne uygun sonuçlar.
- Popüler ve güncel eklentiler.
- Eklenti detayları.
- Lisans bilgisi bulunabiliyorsa gösterme.
- Kaynak kod bağlantısı.
- Kurulum.
- Güncelleme.

Gerçek GNOME Extensions servis sözleşmelerini doğrula. Var olmayan API endpoint'leri oluşturma.

Ağ işlemleri UI thread'ini bloke etmemelidir.

Ağ erişilemediğinde kurulu eklentiler yönetilmeye devam edilebilmelidir.

### 9.3. Uyumluluk ve çakışma

- GNOME Shell sürüm uyumluluğunu kontrol et.
- Hata durumundaki eklentileri belirle.
- Bilinen çakışmalar için doğrulanabilir bir kural sistemi oluştur.
- Aynı işlevi yerine getirebilecek eklentiler için olası çakışma uyarısı göster.
- Doğrulanmamış çakışmaları kesin hata olarak sunma.
- Uyumluluk denetimini zorla devre dışı bırakma.

### 9.4. Eklenti profilleri

Mevcut Workspace Profiles modülüne eklenti profili desteğini entegre et.

- Etkin eklenti listesini kaydet.
- Eklenti sürümlerini kaydet.
- Profil farklarını göster.
- Eksik eklentileri belirt.
- Kullanıcı onayıyla etkinlik durumunu geri yükle.

Eksik eklentiler otomatik olarak kurulmasın. Kurulum için ayrı ve açık onay alınmalıdır.

### 9.5. Güç yönetimi entegrasyonu

Mevcut Hibernate Status Button eklentisi yönetimi genel eklenti yönetim servislerini kullanmalıdır.

Aynı kurulum ve doğrulama kodunu iki farklı yerde tekrar oluşturma.

Güç yönetimi sayfasında ilgili eklentinin durumunu göster ve genel eklenti yöneticisine geçiş sun.

---

## 10. Faz 6 — Sistem ve donanım bilgileri

Yeni bir modül oluştur:

`Sistem Bilgileri / System Information`

Amaç bir benchmark veya tam teşekküllü görev yöneticisi geliştirmek değildir.

Kullanıcıya cihazının ve Linux sisteminin durumunu anlaşılır şekilde göstermek ve tanılama süreçlerine destek olmaktır.

### 10.1. Genel sistem

- Dağıtım.
- Dağıtım sürümü.
- Kernel.
- Kernel mimarisi.
- Hostname.
- Masaüstü ortamı.
- GNOME Shell sürümü.
- Wayland/X11.
- Uptime.
- Python sürümü.
- GTK sürümü.

### 10.2. İşlemci

- İşlemci modeli.
- Fiziksel ve mantıksal çekirdek sayısı.
- Anlık CPU kullanımı.
- Destekleniyorsa frekans.
- Destekleniyorsa sıcaklık.

### 10.3. Bellek

- Toplam RAM.
- Kullanılan RAM.
- Available memory.
- Cache.
- Swap kapasitesi.
- Swap kullanımı.
- zram bilgisi.

### 10.4. Grafik

- GPU modelleri.
- Entegre ve harici GPU.
- Kullanılan sürücüler.
- NVIDIA sürücü sürümü.
- Destekleniyorsa VRAM.
- Destekleniyorsa GPU kullanımı ve sıcaklık.
- Birden fazla GPU desteği.

`nvidia-smi` bulunmadığında uygulama hata vererek kapanmamalıdır.

### 10.5. Depolama

- Diskler.
- Bölümler.
- Dosya sistemi.
- Mount noktaları.
- Kapasite.
- Kullanılan alan.
- Boş alan.

Varsayılan olarak salt okunur bilgi sun.

Disk biçimlendirme, bölüm silme veya riskli disk yönetimi özellikleri ekleme.

### 10.6. Batarya ve güç

- Batarya yüzdesi.
- Şarj durumu.
- Batarya sağlığı, mevcutsa.
- Tasarım ve güncel kapasite.
- Güç profili.
- Adaptör durumu, mevcutsa.
- Güç yönetimi sayfasına bağlantı.

UPower ve desteklenen Linux sistem arayüzlerini değerlendir.

### 10.7. Sistem raporu

Kullanıcı sistem raporunu dışa aktarabilmelidir.

Formatlar:

- İnsan tarafından okunabilir metin.
- JSON.
- Markdown.

Varsayılan anonimleştirme:

- Kullanıcı adı.
- Hostname.
- Home dizini.
- IP adresleri.
- MAC adresleri.
- Cihaz seri numaraları.
- Hassas olabilecek mount noktaları.
- Diğer kişisel bilgiler.

Dışa aktarmadan önce kullanıcıya rapor önizlemesi sun.

Rapor herhangi bir uzak sunucuya otomatik gönderilmemelidir.

---

## 11. Faz 7 — Gelişmiş masaüstü ayarları

Yeni modül:

`Masaüstü Ayarları / Desktop Settings`

GNOME Tweaks benzeri fakat Desktop Studio'nun mevcut tasarım diliyle bütünleşik ve güvenli bir ayar merkezi oluştur.

GSettings ve diğer desteklenen sistem arayüzlerini kullan.

Özellikler yalnızca sistemde destekleniyorsa gösterilmelidir.

### 11.1. Pencere davranışları

- Pencere odaklanma davranışı.
- Başlık çubuğu düğmeleri.
- Pencere ortalama.
- Pencere taşıma davranışları.
- Desteklenen pencere eylemleri.

### 11.2. Animasyon ve görünüm

- Sistem animasyonları.
- Açık/koyu sistem tercihi.
- Font seçenekleri.
- Metin ölçeği.
- Desteklenen tema seçenekleri.
- İmleç boyutu.
- Desteklenen imleç temaları.

Uygulamanın kendi tema ayarı ile sistem genelindeki tema ayarını birbirine karıştırma.

### 11.3. Klavye ve fare

- Fare hızı.
- Doğal kaydırma.
- Touchpad seçenekleri.
- Tap-to-click.
- Klavye tekrar seçenekleri.
- Desteklenen giriş cihazı ayarları.

### 11.4. Çalışma alanları

- Dinamik veya sabit çalışma alanları.
- Çalışma alanı sayısı.
- Birden fazla monitör davranışları.
- Desteklenen workspace seçenekleri.

### 11.5. Klavye kısayolları

- Sistem kısayolları.
- Özel kısayollar.
- Kısayol ekleme.
- Düzenleme.
- Silme.
- Kısayol çakışma tespiti.
- Varsayılan değeri geri yükleme.
- Profil entegrasyonu.

### 11.6. Güvenli ayar sistemi

Her değişiklikten önce:

- Şemanın bulunup bulunmadığını kontrol et.
- Anahtarın mevcut olduğunu kontrol et.
- Veri türünü doğrula.
- Değer aralığını doğrula.
- Anahtarın yazılabilirliğini kontrol et.
- Önceki değeri kaydet.
- Değişikliği uygula.
- Sonucu tekrar oku.

Desteklenmeyen GSettings anahtarlarını zorla oluşturma.

Kontrolsüz `dconf load` kullanma.

---

## 12. Faz 8 — Flatpak uygulama izinleri

Yeni modül:

`Uygulama İzinleri / Application Permissions`

Bu modül Flatseal benzeri temel bir izin yönetimi işlevi sunmalıdır.

SourceDock'un uygulama yönetimi işlevlerini tekrar etmemelidir.

### 12.1. Uygulama listesi

- Kurulu Flatpak uygulamaları.
- Uygulama adı ve simgesi.
- Application ID.
- Kullanıcı veya sistem kurulumu.
- Mevcut izinler.
- Override durumu.

### 12.2. İzin kategorileri

Desteklenen Flatpak seçeneklerini doğrulayarak şu kategorileri değerlendir:

- Dosya sistemi erişimi.
- Ağ erişimi.
- Wayland.
- X11.
- Ses.
- Cihaz erişimi.
- D-Bus erişimi.
- Environment variables.
- Portal izinleri, destekleniyorsa.

Manifest izinleri ile kullanıcı override izinlerini birbirinden ayır.

### 12.3. İşlemler

- Mevcut izinleri görüntüleme.
- Kullanıcı override oluşturma.
- İzin verme.
- İzin kaldırma.
- Varsayılan izinlere dönme.
- Değişiklik önizlemesi.
- Riskli izin uyarısı.
- İşlem geçmişi.
- Geri alma.

Sistem genelindeki izin değişiklikleri varsayılan olarak yapılmamalıdır.

Uygulama güvenliğini azaltan izinleri kullanıcıya açıkça belirt.

Host dosya sistemine tam erişim gibi geniş izinler için özel onay mekanizması kullan.

Flatpak override komutları argüman listesiyle ve doğrulanmış uygulama kimlikleriyle çalıştırılmalıdır.

---

## 13. Faz 9 — Sistem bakımı ve sağlık merkezi

Yeni modül:

`Sistem Bakımı / System Maintenance`

Amaç agresif bir sistem temizleyici geliştirmek değildir.

Güvenli, öngörülebilir ve kullanıcı kontrolündeki tanılama ve bakım işlemleri sun.

### 13.1. Sağlık kontrolleri

- Disk doluluk oranları.
- Kullanıcı servis hataları.
- Bozuk başlangıç girdileri.
- Bozuk masaüstü kısayolları.
- Eksik uygulama referansları.
- Uyumsuz GNOME eklentileri.
- Eksik sistem bağımlılıkları.
- Watcher durumu.
- Profil işlem hataları.
- Güç yönetimi hazırlığı.
- Kaynak kullanımı.

### 13.2. Güvenli bakım

Değerlendirilebilecek işlemler:

- Desktop Studio'nun kendi geçici dosyalarını temizleme.
- Kullanıcının onayıyla eski Desktop Studio işlem geçmişlerini temizleme.
- Eski Desktop Studio yedeklerini listeleme ve seçerek kaldırma.
- Geçersiz Desktop Studio kayıtlarını onarma.
- Bozuk kullanıcı başlangıç girdileri için güvenli çözüm.
- SourceDock'a ilgili paket bakım ekranı üzerinden yönlendirme.

Her temizleme işleminde:

- Silinecek dosyaların listesi.
- Tahmini kazanılacak alan.
- Dosyaların ait olduğu uygulama.
- Risk seviyesi.
- Kullanıcı onayı.

Şunları yapma:

- Otomatik `apt autoremove`.
- Kullanıcı klasörlerinde kontrolsüz dosya silme.
- Sistem günlüklerini otomatik temizleme.
- RAM temizleme adı altında cache zorla boşaltma.
- Kernel parametrelerini performans adı altında değiştirme.
- Bilinmeyen servisleri otomatik devre dışı bırakma.
- Registry cleaner benzeri sahte optimizasyonlar.
- Yapay sistem sağlık puanları üretme.

---

## 14. Faz 10 — Güç yönetimi modülünün tamamlanması

Mevcut Güç Yönetimi sayfasını koru ve iyileştir.

### 14.1. Hazırda bekletme

Mevcut özellikler:

- `CanHibernate`.
- `CanHybridSleep`.
- `CanSuspendThenHibernate`.
- RAM ve swap kontrolü.
- zram tespiti.
- Secure Boot.
- Kernel resume parametreleri.
- NVIDIA servisleri.
- GNOME hazırda bekletme eklentisi.
- Polkit izinleri.
- Yedekleme.
- Gelişmiş yapılandırma.

Her kontrol için gerçek durum, açıklama ve gerekli çözüm gösterilmelidir.

RAM ile swap boyutunun karşılaştırılması tek başına hazırda bekletmenin kesin çalışacağını göstermemelidir.

Sonuçları:

- Hazır.
- Ek yapılandırma gerekli.
- Kullanıcı yetkisi gerekli.
- Desteklenmiyor.
- Doğrulanamadı.

olarak sınıflandır.

### 14.2. Güç profilleri

Sistemde destekleniyorsa:

- Power Saver.
- Balanced.
- Performance.

profillerini görüntüle ve değiştir.

Sistemde kullanılan güç profili altyapısını belirle.

TLP, power-profiles-daemon ve benzeri araçlar arasında çakışma oluşturma.

Mevcut güç yönetimi araçlarını kullanıcı onayı olmadan kurma veya kaldırma.

### 14.3. Uyku ayarları

Desteklenen sistem arayüzleri üzerinden:

- Ekranın kapanma süresi.
- Boşta kalınca uyku.
- Bataryada uyku davranışı.
- Adaptörde uyku davranışı.
- Kapak kapatma davranışı, güvenli şekilde destekleniyorsa.

gibi ayarları değerlendir.

Önemli sistem yapılandırmalarını masaüstü tercihi gibi ele alma.

---

## 15. Faz 11 — Workspace Profiles geliştirmeleri

Mevcut `.zdsprofile` formatını Desktop Studio'nun ayırt edici özelliklerinden biri hâline getir.

Amaç kullanıcının Linux çalışma ortamı yapılandırmasını taşınabilir şekilde kaydedebilmesidir.

Profil kategorileri:

- Masaüstü ayarları.
- Pencere davranışları.
- GNOME eklenti listesi.
- Etkin eklenti durumları.
- Klavye kısayolları.
- Masaüstü yerleşimleri.
- Masaüstü kısayolları.
- Başlangıç uygulamaları.
- Kullanıcı servisleri.
- Kurulu uygulama envanteri.
- Desktop Studio tercihleri.
- SourceDock tercihleri, güvenli ve destekleniyorsa.
- Flatpak izinleri, ayrı seçim ve risk onayıyla.

Profil oluştururken kullanıcı hangi kategorilerin kaydedileceğini seçebilmelidir.

### 15.1. Profil yönetimi

- Oluştur.
- Yeniden adlandır.
- Kopyala.
- Sil.
- İçe aktar.
- Dışa aktar.
- Karşılaştır.
- Seçerek uygula.
- Geri dönüş noktası oluştur.
- Önceki geri dönüş noktasını uygula.

### 15.2. Uyumluluk

Profiller şu bilgilerle birlikte saklanmalıdır:

- Schema sürümü.
- Uygulama sürümü.
- Dağıtım.
- GNOME sürümü.
- Oluşturma tarihi.
- Mevcut kategoriler.
- Gerekli özellikler.

Farklı dağıtımlar ve GNOME sürümleri arasında uyumluluk uyarıları sun.

Her bileşen bağımsız olarak uygulanabilir, uyumsuz veya atlanabilir olmalıdır.

### 15.3. Diff ekranı

Karşılaştırma ekranı aşağıdaki bilgileri gösterebilmelidir:

- Mevcut değer.
- Profildeki değer.
- Değişiklik türü.
- Uyumluluk.
- Risk.
- Geri alınabilirlik.
- Kullanıcı seçimi.

Bütün profil içeriğini tek tıklamayla kontrolsüz uygulama.

### 15.4. Örnek kullanım senaryosu

Kullanıcı yeni bir Zorin OS veya desteklenen Ubuntu kurulumu yaptığında:

1. Desktop Studio'yu kurar.
2. Önceki bilgisayarından aldığı `.zdsprofile` dosyasını içe aktarır.
3. Uyumluluk raporunu inceler.
4. Değişiklikleri karşılaştırır.
5. İstediği ayarları seçer.
6. Önceki ayarların yedeği alınır.
7. Uygun ayarlar geri yüklenir.
8. Eksik uygulamalar için SourceDock kurulum planı hazırlanır.
9. Kullanıcı SourceDock üzerinden uygulama kurulumlarını ayrıca onaylar.

Bu senaryo gerçek testlerle doğrulanmalıdır.

---

## 16. Faz 12 — SourceDock entegrasyonu

SourceDock ve Desktop Studio bağımsız uygulamalar olarak kalmalıdır.

Birinin bulunmaması diğerinin çalışmasını engellememelidir.

### SourceDock sorumlulukları

- Uygulama keşfi.
- Uygulama mağazası.
- Paket kurulumu.
- Paket kaldırma.
- Paket güncelleme.
- Yazılım kaynakları.
- Paket yönetimi.

### Desktop Studio sorumlulukları

- Masaüstü ayarları.
- GNOME eklentileri.
- Başlangıç uygulamaları.
- Kullanıcı servisleri.
- Güç yönetimi.
- Sistem bilgileri.
- Tanılama.
- Workspace Profiles.
- Flatpak izinleri.
- İşlem geçmişi.
- Sistem bakım kontrolleri.

Mevcut `docs/INTEGRATION.md` içerisindeki CLI ve JSON sözleşmesini incele.

Korunması gereken sözleşmeler:

- `--integration-capabilities`
- `--export-inventory`
- `--restore-app-list`
- `--details`
- `--uninstall`
- `--updates`
- Desktop Studio `--page`

Mevcut özellikleri ve argument davranışlarını doğrula.

Gerekirse geriye uyumlu yeni giriş noktaları ekle:

```text
--page extensions
--page system-information
--page desktop-settings
--page permissions
--page maintenance
--page power
--page profiles
```

Uygulama kimliğiyle belirli bir izin veya başlangıç girdisi sayfasının açılabilmesini değerlendir.

Örnek akışlar:

- SourceDock uygulama detayından Desktop Studio izin ekranını açar.
- SourceDock uygulama detayından başlangıç ayarlarını açar.
- Desktop Studio uygulama envanterinden SourceDock uygulama detayını açar.
- Desktop Studio profilindeki uygulama listesini SourceDock kurulum planına aktarır.
- Desktop Studio eksik uygulama güncellemeleri için SourceDock'a yönlendirir.

Mevcut SourceDock kaynak kodunu incelemeden var olmayan CLI seçeneklerini varsayma.

Entegrasyon sözleşmesini sürümlendir.

İçe aktarılan JSON verilerinde boyut ve schema doğrulaması yap.

Desktop Studio ve SourceDock lisans sınırlarını koru.

MIT ve GPL lisanslı bileşenler arasındaki kod paylaşımını otomatik olarak uygun kabul etme. Mevcut CLI/JSON entegrasyon yaklaşımını tercih et ve üçüncü taraf kod kullanımının lisans gereksinimlerini ayrı değerlendir.

---

## 17. Faz 13 — Profesyonel kullanıcı arayüzü ve tasarım sistemi

Mevcut GTK3 arayüzünü ve Zorin UI Kit'i temel al.

GTK4 veya başka framework'e kapsamlı geçiş yapma. Böyle bir geçiş ancak ayrı bir uzun vadeli teknik karar olarak değerlendirilebilir.

Amaç tüm uygulamalarda tutarlı ve yeniden kullanılabilir bir tasarım dili oluşturmaktır.

### 17.1. Önerilen navigasyon

**Genel**

- Genel Bakış
- Sistem Bilgileri

**Masaüstü**

- Masaüstü Ayarları
- Simge Ayarları
- Masaüstü Kısayolları
- Masaüstü Yerleşimleri
- GNOME Eklentileri

**Sistem**

- Uygulamalar
- Başlangıç Uygulamaları
- Arka Plan Servisleri
- Uygulama İzinleri
- Güç Yönetimi
- Sistem Bakımı
- Tanılama

**Çalışma Ortamı**

- Profiller
- İşlem Geçmişi

**Uygulama**

- Ayarlar
- Yardım ve Hakkında

Mevcut navigasyon bileşenlerini koruyarak gerekirse bu gruplamayı iyileştir.

Sidebar aşırı kalabalık olmamalıdır.

Daraltılabilir bölüm grupları veya mevcut UI Kit'in desteklediği benzer navigasyon mekanizmalarını değerlendir.

### 17.2. Genel bakış ekranı

Genel bakış kullanıcının sistem durumunu ve önemli işlemleri hızlıca görebildiği bir merkez olmalıdır.

Gösterilebilecek kartlar:

- Sistem bilgileri.
- CPU/RAM durumu.
- Kurulu uygulama sayısı.
- Başlangıç uygulamaları.
- Kullanıcı servisleri.
- Başarısız servisler.
- GNOME eklentileri.
- Güç yönetimi hazırlığı.
- Masaüstü yerleşimi.
- Son profil.
- Son işlem.
- SourceDock durumu.

Her kart ilgili sayfaya yönlendirebilmelidir.

Kartlar gerçek veriler kullanmalıdır.

### 17.3. Ortak bileşenler

Aşağıdaki bileşenleri ortaklaştır:

- Sayfa başlıkları.
- Açıklama metinleri.
- Durum kartları.
- Bilgi kartları.
- Uyarı banner'ları.
- Arama alanları.
- Filtreler.
- Liste satırları.
- Boş durum ekranları.
- Yükleme ekranları.
- Hata ekranları.
- Onay diyalogları.
- Ayrıntı diyalogları.
- Riskli işlem diyalogları.
- Toast veya bildirim bileşenleri.
- İlerleme göstergeleri.
- Status badge'leri.
- Context menu bileşenleri.

Bunlar uygun durumlarda doğrudan ortak UI Kit içerisinde yeniden kullanılabilir hâle getirilmelidir.

### 17.4. Görsel kurallar

- Mevcut Desktop Studio marka kimliğini koru.
- SourceDock ile görsel tutarlılık sağla.
- Aşırı büyük başlıklar kullanma.
- Aşırı boşluk bırakma.
- Kartları gereksiz biçimde iç içe yerleştirme.
- Aşırı renk kullanma.
- Gereksiz dekoratif gradient ekleme.
- Emoji yerine tutarlı sistem ikonları kullan.
- Riskli işlemleri görsel olarak ayır.
- Renkleri tek başına anlam taşıyan gösterge olarak kullanma.
- Açık/koyu tema uyumluluğunu koru.
- Sistem tema seçeneğini koru.
- Mevcut %90, %100, %110 ve %125 ölçekleme seçeneklerini koru ve test et.

### 17.5. Erişilebilirlik

- Klavyeyle navigasyon.
- Mantıklı tab sırası.
- Erişilebilir widget isimleri.
- Tooltip.
- Focus göstergesi.
- Yeterli renk kontrastı.
- Metin taşmalarının önlenmesi.
- Uzun Türkçe ve İngilizce metinlerde doğru görünüm.
- Minimum pencere boyutunda kullanılabilirlik.
- HiDPI uyumluluğu.

### 17.6. UI performansı

Ağ, disk tarama ve sistem komutları GTK main thread üzerinde çalıştırılmamalıdır.

Uzun işlemler sırasında:

- Yükleniyor durumu göster.
- Kullanıcının aynı işlemi tekrar başlatmasını engelle.
- Güvenli durumlarda iptal seçeneği sun.
- Sonuçları GLib/GTK main thread üzerinden UI'ya aktar.

Gereksiz sürekli sistem sorgularını önle.

Sayfa görünür olmadığında yüksek frekanslı metrik güncellemelerini durdur.

---

## 18. Faz 14 — Uluslararasılaştırma

Mevcut Türkçe ve İngilizce desteğini eksiksiz hâle getir.

Türkçe ve İngilizce birinci sınıf diller olarak desteklenmelidir.

Mevcut `i18n.py` mimarisini değerlendir.

Çeviri sistemi aşırı büyümüşse geriye uyumlu şekilde JSON, gettext veya uygun başka bir çeviri mimarisine geçişi değerlendir.

Ancak gereksiz kapsam genişletme yapma.

Tüm yeni ekranlarda:

- Başlıklar.
- Açıklamalar.
- Butonlar.
- Hata mesajları.
- Tooltip.
- Onay diyalogları.
- Boş durum ekranları.
- Durum metinleri.
- Filtreler.
- İşlem geçmişi kategorileri.

çevrilebilir olmalıdır.

Kod içerisinde dağınık hardcoded UI metinlerini azalt.

İngilizce ve Türkçe anahtar eşitliğini test et.

Eksik çeviriler için güvenli fallback sağla.

İleride yeni diller eklenebilmesi için katkı dokümantasyonu oluştur.

Almanca, İspanyolca, Fransızca ve diğer diller için altyapı genişletilebilir olabilir; doğrulanmamış otomatik çevirileri tamamlanmış dil desteği olarak yayınlama.

---

## 19. Faz 15 — Test altyapısı

Mevcut 17 test dosyasını ve mevcut CI sistemini incele.

Mevcut testleri kaldırarak kolay başarı elde etme.

Testlerin gerçekten beklenen davranışları doğruladığını kontrol et.

### 19.1. Unit testler

Aşağıdaki alanları kapsa:

- Ortak komut yürütme.
- Capability detection.
- Atomic I/O.
- Veri doğrulama.
- Masaüstü kısayolları.
- LayoutStore.
- Desktop Watcher.
- Uygulama envanteri.
- XDG Autostart.
- Systemd user services.
- Process metrics.
- Journal redaction.
- GNOME extension metadata.
- Eklenti arşiv doğrulaması.
- Hardware information parser'ları.
- Flatpak permission parser'ları.
- Power readiness.
- Polkit rule generation.
- Güç yapılandırması rollback.
- Workspace profile schema.
- Profile archive security.
- Profile compatibility.
- Profile diff.
- Profile rollback.
- SourceDock integration contract.
- Çeviri anahtarları.

### 19.2. Güvenlik testleri

Özellikle:

- Path traversal.
- Symlink.
- Geçersiz archive member.
- Duplicate archive entry.
- Zip bomb sınırları.
- Kötü amaçlı profil.
- Geçersiz uygulama kimliği.
- Geçersiz systemd unit adı.
- Command injection girişleri.
- Keyfî privileged file operation.
- Manifest manipülasyonu.
- İşlem ortasında çökme.
- Rollback başarısızlığı.
- Timeout.
- Hassas veri sızıntısı.

test edilmelidir.

Testler gerçek sistem dosyalarına zarar vermemelidir.

Geçici dizinler, fixture'lar ve mock servisler kullan.

### 19.3. GTK smoke testleri

Xvfb altında:

- Uygulama açılışı.
- Tüm sayfalara erişim.
- Sidebar navigasyonu.
- Tema değişimi.
- Ölçekleme.
- Dil değişimi.
- Boş durumlar.
- Eksik bağımlılık durumları.
- Hata diyalogları.
- Temel controller davranışları.

test edilmelidir.

### 19.4. Entegrasyon testleri

Uygun izole ortamlarda:

- Temiz `.deb` kurulumu.
- Uygulamanın bağımsız açılması.
- SourceDock olmadan açılması.
- SourceDock entegrasyonu.
- UI Kit bağımlılığının bulunması.
- v2.1.0'dan v3.0.0'a yükseltme.
- Mevcut kullanıcı tercihlerinin korunması.
- Layout kayıtlarının korunması.
- Workspace profile round-trip.
- Paket kaldırma sonrasında sistemin bozulmaması.

### 19.5. Gerçek sistem test matrisi

Mümkün olan gerçek ortamlarda:

| Ortam | Oturum |
|---|---|
| Zorin OS 18.x | Wayland |
| Zorin OS 18.x | X11 |
| Ubuntu 24.04 LTS | Wayland |
| Ubuntu 24.04 LTS | X11, mevcutsa |
| Diğer GNOME dağıtımları | Deneysel |

Zorin'e özgü özelliklerle genel GNOME özelliklerini ayır.

Test edilemeyen ortamları desteklenmiş veya doğrulanmış olarak gösterme.

VM bulunmuyorsa gerçek sistem testlerini bekleyen manuel QA maddeleri olarak kaydet.

Host sistemde gerçek hibernate, GRUB değişikliği veya Polkit değişikliği testlerini kullanıcı onayı olmadan gerçekleştirme.

### 19.6. Test kalitesi

- Test sayısını yapay biçimde artırma.
- Önemsiz assertion'lar oluşturma.
- Sadece mock sonucu doğrulamakla yetinme.
- Edge case'leri test et.
- Hatalı işlem akışlarını test et.
- Gerçek davranış sözleşmelerini doğrula.

Test sonucunu doğru raporla:

- Passed.
- Failed.
- Skipped.
- Xfailed.
- Not executed.

Çalıştırılmamış testleri başarılı olarak gösterme.

---

## 20. Faz 16 — CI/CD ve kod kalitesi

GitHub Actions workflow'larını iyileştir.

Mevcut CI yalnızca `main` push ve pull request gibi sınırlı tetikleyiciler içeriyor olabilir.

Geliştirme branch'lerinin de doğrulanmasını sağla.

### CI aşamaları

1. Checkout.
2. Sabitlenmiş bağımlılıkların kurulması.
3. UI Kit bağımlılığının kurulması.
4. Syntax validation.
5. Ruff veya uygun lint.
6. Formatting check.
7. Unit tests.
8. Security tests.
9. GTK smoke tests.
10. `.deb` build.
11. Paket metadata kontrolü.
12. Paket içeriği kontrolü.
13. İzole kurulum testi, mümkünse.
14. Artifact oluşturma.

Uygun durumlarda:

- Test coverage.
- Python type checking.
- Dependency audit.
- CodeQL.
- Dependabot.
- ShellCheck.
- Desktop Entry validation.
- AppStream validation.

eklenebilir.

Yapay veya gereksiz kalite araçlarıyla projeyi ağırlaştırma.

Mevcut kod tabanında büyük miktarda lint hatası varsa kontrollü şekilde düzelt; mevcut işlevleri bozacak otomatik toplu değişiklikler yapma.

CI workflow'ları minimum GitHub izinleriyle çalışmalıdır.

CI içerisine secret veya özel yerel yol ekleme.

Workflow loglarında hassas bilgiler görünmemelidir.

Release workflow'u yalnızca doğrulanmış sürüm tag'leri üzerinden çalışmalıdır.

---

## 21. Faz 17 — Debian ve Flatpak paketleme

### 21.1. Debian paketi

Mevcut `build_deb.sh` dosyasını kapsamlı biçimde düzenle.

Mevcut paket adı:

`zorin-icon-settings`

Bu isim eski sürümlerle uyumluluk amacıyla korunabilir.

Ancak yeni ürün adı Desktop Studio olduğundan uygun bir paket adı geçişini değerlendir.

Paket adı değişecekse:

- Mevcut kullanıcıların yükseltme yolu.
- Breaks/Replaces/Provides gereksinimleri.
- Eski CLI komutlarının korunması.
- Kullanıcı yapılandırma dizinleri.
- Desktop Entry kimliği.
- SourceDock entegrasyonu.

detaylı biçimde düşünülmelidir.

Gereksiz paket adı değişikliğiyle eski kurulumları bozma.

Paket içerisinde:

- Doğru sürüm.
- Güncel ürün açıklaması.
- Geçerli maintainer bilgisi.
- Gerçek bağımlılıklar.
- UI Kit.
- Lisanslar.
- App icon.
- Desktop Entry.
- AppStream metadata.
- Gerekiyorsa Polkit helper ve policy dosyaları.
- Uygun dosya izinleri.

bulunmalıdır.

`ali@example.com` gibi placeholder maintainer bilgilerini gerçek bilgi bulunabiliyorsa düzelt; bilinmeyen kişisel bilgileri uydurma.

Temiz bir ortamda `.deb` oluşturulabilmelidir.

Paketleme işlemi sessizce eksik bağımlılıkla tamamlanmamalıdır.

Mümkünse reproducible build yaklaşımını değerlendir.

### 21.2. Flatpak

Mevcut Flatpak ve Flathub manifestlerini incele.

Eski `v2.0.1` kaynak referansı ve mevcut modül paketleme eksikliklerini düzelt.

Şu dosyaları değerlendir:

- `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.json`
- `packaging/flatpak/com.github.aliafacan.ZorinDesktopStudio.flathub.json`
- Desktop Entry.
- AppStream metainfo.
- Build helper.

Runtime sürümünün mevcut destek durumunu doğrula.

Desktop Studio geniş sistem entegrasyonu olan bir uygulamadır. Flatpak sandbox içerisinde bütün özelliklerin aynı şekilde çalışacağını varsayma.

Aşağıdaki capability'leri değerlendir:

- Host systemd.
- GNOME Extensions.
- GSettings.
- Host `/proc`.
- D-Bus.
- Polkit.
- Masaüstü dosyaları.
- Flatpak override yönetimi.
- Güç yönetimi.

Flatpak izinlerini kontrolsüz şekilde genişletme.

Gerekliyse Flatpak sürümü için özellik matrisi oluştur.

Sandbox ile uyumsuz özellikleri güvenli şekilde devre dışı bırak.

Flatpak paketini başarıyla oluşturup işlevleri doğrulamadan Flathub-ready veya Flathub-approved olarak tanımlama.

`.deb` dağıtımı öncelikli olabilir. Güvenli ve eksiksiz olmayan Flatpak dağıtımını zorla kararlı sürüme dahil etme.

---

## 22. Faz 18 — Açık kaynak proje dokümantasyonu

GitHub reposu ilk kez ziyaret eden bir geliştiriciye projenin ne yaptığını, nasıl çalıştığını ve nasıl katkı verileceğini açıklamalıdır.

### 22.1. README.md

İngilizce ana README oluştur.

İçerik:

- Proje adı ve kısa açıklama.
- Ürün amacı.
- Güncel ekran görüntüleri.
- Özellik kategorileri.
- Desteklenen dağıtımlar.
- Wayland/X11 uyumluluğu.
- Kurulum.
- Kaynak koddan çalıştırma.
- `.deb` build.
- Gereksinimler.
- Mimari özeti.
- SourceDock entegrasyonu.
- Zorin UI Kit.
- Güvenlik yaklaşımı.
- Testler.
- Bilinen sınırlamalar.
- Katkıda bulunma.
- Lisans.
- Release bağlantıları.
- Roadmap.

README gereksiz uzun bir teknik belgeye dönüşmemelidir.

Detaylı teknik konular `docs/` klasörüne bağlantı olarak verilmelidir.

Var olmayan release veya doğrulanmamış badge oluşturma.

### 22.2. README.tr.md

İngilizce README ile içerik açısından uyumlu Türkçe README oluştur.

Türkçe çeviri eksik veya eski kalmamalıdır.

### 22.3. Teknik dokümantasyon

Aşağıdaki belgeleri oluştur veya güncelle:

```text
docs/
├── ARCHITECTURE.md
├── TECHNICAL_AUDIT.md
├── DEVELOPMENT.md
├── INTEGRATION.md
├── SECURITY.md
├── PROFILE_FORMAT.md
├── POWER_MANAGEMENT.md
├── EXTENSION_MANAGEMENT.md
├── COMPATIBILITY.md
├── PACKAGING.md
├── TESTING.md
├── USER_GUIDE.md
├── ROADMAP.md
├── RELEASE_CHECKLIST.md
└── PROGRESS.md
```

Mevcut belgeleri gereksiz tekrarlarla çoğaltma.

Mimari doküman içerisinde Mermaid diyagramları kullanabilirsin.

Gösterilecek akışlar:

- Desktop Studio genel mimarisi.
- SourceDock entegrasyonu.
- UI ve backend katmanları.
- Workspace Profile restore işlemi.
- Güvenli privileged operation akışı.
- Capability detection.
- Paketleme ve CI akışı.

### 22.4. Açık kaynak topluluk dosyaları

Kök dizinde uygun dosyaları oluştur veya güncelle:

- `LICENSE`
- `CONTRIBUTING.md`
- `CODE_OF_CONDUCT.md`
- `SECURITY.md`
- `CHANGELOG.md`
- `README.md`
- `README.tr.md`

GitHub içerisinde:

```text
.github/
├── ISSUE_TEMPLATE/
│   ├── bug_report.yml
│   ├── feature_request.yml
│   └── config.yml
├── PULL_REQUEST_TEMPLATE.md
├── dependabot.yml
└── workflows/
```

Bug report formunda:

- Desktop Studio sürümü.
- Dağıtım.
- GNOME sürümü.
- Wayland/X11.
- Tekrar oluşturma adımları.
- Beklenen davranış.
- Gerçek davranış.
- Anonimleştirilmiş hata raporu.

istenebilir.

Kullanıcıların hassas bilgilerini paylaşmamaları konusunda uyarı ekle.

### 22.5. Lisans denetimi

- Desktop Studio MIT lisansını doğrula.
- Zorin UI Kit lisansını doğrula.
- Üçüncü taraf kodların lisanslarını incele.
- Harici GNOME eklentilerinin lisanslarını koru.
- Gerekli copyright bildirimlerini ekle.
- Üçüncü taraf kaynak kodu lisans koşulları sağlanmadan repoya kopyalama.
- Gerekirse `THIRD_PARTY_NOTICES.md` oluştur.

GNOME ve Zorin OS ile resmî bağlılık bulunmadığı sürece projeyi bağımsız bir topluluk projesi olarak tanımla.

Logo ve marka kullanımlarını incele.

---

## 23. Faz 19 — Görsel doğrulama ve GitHub sunumu

Gerçek uygulama ekranlarından güncel görüntüler oluştur.

Sahte mockup'ları gerçek uygulama ekran görüntüsü olarak kullanma.

Görüntülenmesi gereken başlıca sayfalar:

- Genel Bakış.
- Masaüstü Ayarları.
- Masaüstü Yerleşimleri.
- GNOME Eklentileri.
- Başlangıç Uygulamaları.
- Arka Plan Servisleri.
- Sistem Bilgileri.
- Güç Yönetimi.
- Uygulama İzinleri.
- Workspace Profiles.
- Tanılama.
- İşlem Geçmişi.

Açık ve koyu tema örnekleri hazırla.

Her ekran görüntüsünde:

- Tutarlı pencere boyutu.
- Tutarlı ölçekleme.
- Okunabilir metinler.
- Kırpılmamış UI bileşenleri.
- Gerçek sistem verileri veya açıkça işaretlenmiş demo verileri.
- Hassas kişisel bilgilerin gizlenmesi.

sağlanmalıdır.

GitHub README için en güçlü birkaç ekran görüntüsünü seç.

Diğerlerini ayrı bir screenshot gallery dokümanında kullan.

Mümkünse gerçek uygulamayı gösteren kısa demo videosu veya GIF hazırlamak için uygun altyapı oluştur.

Oluşturulmamış demo dosyalarına link verme.

---

## 24. Faz 20 — Performans ve kaynak kullanımı

Desktop Studio bir sistem yönetimi uygulaması olduğu için kendisinin gereksiz sistem kaynağı tüketmemesi gerekir.

Ölçülecekler:

- Uygulama açılış süresi.
- Boşta RAM kullanımı.
- Boşta CPU kullanımı.
- Aktif metrik güncellemesi sırasındaki CPU kullanımı.
- Büyük uygulama envanterinde listeleme performansı.
- Başlangıç girdisi tarama süresi.
- Servis tarama süresi.
- Eklenti tarama süresi.
- Workspace Profile oluşturma süresi.
- Desktop Watcher kaynak kullanımı.

Önce mevcut değerleri ölç.

İyileştirmeleri ölçümlere göre gerçekleştir.

Teknik olarak:

- Lazy loading.
- Pagination veya virtualization, gerçekten gerekiyorsa.
- Debounce.
- Cache.
- Uygun yenileme aralıkları.
- Tekrarlanan subprocess çağrılarının azaltılması.
- Gerekli yerlerde D-Bus kullanımı.
- Thread yönetimi.
- Arka plan worker yaşam döngüsü.

uygulanabilir.

Gerçek performans ölçümü olmadan yüzde iyileşme iddiaları oluşturma.

---

## 25. Faz 21 — Sürüm hazırlığı

Hedef kararlı sürüm `v3.0.0` olacaktır.

Ancak tüm yayın engelleyici gereksinimler tamamlanmadan kararlı sürüm yayınlanmamalıdır.

Gerekirse önce:

`v3.0.0-beta.1`

veya:

`v3.0.0-rc.1`

için hazırlık yap.

Sürüm bilgilerini tek bir güvenilir kaynaktan yönetmeyi değerlendir.

Aşağıdakiler arasında sürüm uyumu sağla:

- `constants.py`
- Python packaging metadata.
- Debian packaging.
- Flatpak manifest.
- AppStream.
- README.
- CHANGELOG.
- Release workflow.

### Yayın engelleyici koşullar

- Temiz checkout ile uygulama kurulamıyor.
- UI Kit bağımlılığı bulunamıyor.
- Uygulama başlangıçta çöküyor.
- Mevcut kullanıcı ayarları kayboluyor.
- Yetkili işlemler güvenli değil.
- Profil geri yükleme işlemleri kurtarılamıyor.
- Testlerde kritik hatalar bulunuyor.
- `.deb` paketi eksik.
- Desteklenmeyen özellikler çalışıyor gibi gösteriliyor.
- Lisans sorunları bulunuyor.

Bu koşullardan biri mevcutsa kararlı yayın hazırlığı tamamlandı olarak işaretleme.

Güvenli şekilde devre dışı bırakılmış deneysel özellikler açıkça belgelenebilir.

---

## 26. Uygulama sıralaması

Aşağıdaki öncelik sırasına uy:

### P0 — Yayın engelleyici düzeltmeler

1. Mevcut kod ve branch analizi.
2. Kullanıcı değişikliklerinin korunması.
3. UI Kit bağımlılığı.
4. Temiz kurulum.
5. Güç yönetimi güvenliği.
6. Profil rollback güvenliği.
7. Eklenti arşiv güvenliği.
8. Mevcut modüllerin regresyon testleri.
9. Paketleme.
10. CI doğrulaması.

### P1 — Temel yeni özellikler

1. GNOME eklenti yöneticisi.
2. Sistem ve donanım bilgileri.
3. Gelişmiş masaüstü ayarları.
4. Güç yönetiminin tamamlanması.
5. Workspace Profiles geliştirmeleri.
6. SourceDock entegrasyonu.
7. Tutarlı UI ve erişilebilirlik.

### P2 — Ek ürün özellikleri

1. Flatpak uygulama izinleri.
2. Güvenli sistem bakım merkezi.
3. Gelişmiş tanılama.
4. Performans optimizasyonları.
5. Flatpak dağıtım doğrulaması.

### P3 — Profesyonel açık kaynak sunumu

1. README.
2. Ekran görüntüleri.
3. Teknik belgeler.
4. Topluluk dosyaları.
5. Issue ve PR şablonları.
6. Roadmap.
7. Release hazırlığı.

P3 başlığı altındaki sunum işleri son sırada yer alsa da P0 ve P1 tamamlandığında profesyonel başvuru için gerekli README ve temel ekran görüntülerini hazır hâle getir.

Bir özelliğin kapsamı beklenenden büyükse önce güvenli ve kullanılabilir MVP oluştur. Yarım kalmış butonları çalışan özellik gibi sunma.

---

## 27. İlerleme kaydı

Çalışma boyunca `docs/PROGRESS.md` dosyasını güncel tut.

Her faz için:

- Hedef.
- Yapılan işlemler.
- Değiştirilen dosyalar.
- Teknik kararlar.
- Çalıştırılan testler.
- Gerçek test sonuçları.
- Açık kalan maddeler.
- Bilinen sınırlamalar.
- Sonraki adımlar.
- Commit SHA.

bilgilerini kaydet.

Uzun süreli geliştirme sırasında context kaybı yaşanırsa bu dosya üzerinden çalışmanın kaldığı yerden sürdürülebilmesi gerekir.

Ayrıca uygun bir `AGENTS.md` dosyası oluştur veya güncelle.

Bu dosyada:

- Proje mimarisi.
- Geliştirme kuralları.
- Test komutları.
- Paketleme komutları.
- Güvenlik sınırları.
- SourceDock entegrasyon ilkeleri.
- UI Kit kullanım ilkeleri.
- GNOME görünümü geliştirmesinin askıya alınmış olması.
- Git çalışma kuralları.

bulunmalıdır.

---

## 28. Kabul kriterleri

Çalışma sonunda aşağıdakiler sağlanmalıdır:

- Desktop Studio temiz bir repo checkout sonrasında belgelenen yöntemle çalıştırılabiliyor.
- UI Kit bağımlılığı geliştiricinin kişisel dizin yapısından bağımsız.
- SourceDock kurulu olmadığında uygulama çalışıyor.
- Desteklenmeyen GNOME özellikleri güvenli şekilde devre dışı kalıyor.
- Mevcut v2.1.0 kullanıcı ayarları korunuyor.
- Yeni modüller gerçekten çalışıyor.
- Güç yönetimi güvenli.
- Profil geri alma mekanizması hata dayanıklı.
- GNOME eklenti kurulumu doğrulanmış.
- Flatpak izinleri kontrollü ve anlaşılır.
- UI uzun işlemler sırasında donmuyor.
- Türkçe ve İngilizce çeviriler eksiksiz.
- Açık ve koyu tema tutarlı.
- Kullanıcı hataları anlaşılır şekilde gösteriliyor.
- Otomatik testler gerçek sonuçlarıyla raporlanıyor.
- `.deb` paketi temiz ortamda oluşturulabiliyor.
- GitHub Actions yapılandırması doğrulanıyor.
- README güncel ve profesyonel.
- Teknik mimari belgelenmiş.
- Üçüncü taraf lisansları korunmuş.
- Bilinen sınırlamalar açıkça belirtilmiş.
- Uygulama mevcut masaüstü ortamını kontrolsüz biçimde değiştirmiyor.

---

## 29. Final teknik rapor

Tüm çalışmalar sonunda şu başlıklardan oluşan bir teknik sonuç raporu oluştur:

1. Başlangıçtaki proje durumu.
2. Tespit edilen kritik sorunlar.
3. Giderilen güvenlik açıkları.
4. Mimari iyileştirmeler.
5. Tamamlanan mevcut özellikler.
6. Eklenen yeni özellikler.
7. UI/UX geliştirmeleri.
8. SourceDock entegrasyonu.
9. Zorin UI Kit entegrasyonu.
10. Test sonuçları.
11. Performans ölçümleri.
12. Paketleme sonuçları.
13. Desteklenen sistemler.
14. Doğrulanmamış sistemler.
15. Bilinen sınırlamalar.
16. Bekleyen manuel QA işlemleri.
17. Oluşturulan commit'ler.
18. Değiştirilen önemli dosyalar.
19. Yayın hazırlığı durumu.
20. Önerilen sonraki geliştirmeler.

Yapılmamış işlemleri yapılmış gibi raporlama.

Test edilmemiş özellikleri başarılı olarak işaretleme.

Gerçek host sistemde riskli işlemleri otomatik gerçekleştirme.

Kullanıcının mevcut sistemini bozma.

---

## 30. Son çalışma talimatı

Şimdi mevcut çalışma dizinini, repository durumunu ve ilgili bağımlılıkları inceleyerek başla.

Yalnızca plan oluşturup durma. Geliştirmeleri aşamalı olarak uygula.

Mevcut branch'teki tamamlanmış çalışmaları yeniden yazmak yerine doğrula, düzelt ve genişlet.

Her faz sonunda:

1. İlgili testleri çalıştır.
2. Bulunan hataları düzelt.
3. Dokümantasyonu güncelle.
4. Güvenli ve anlamlı bir commit oluştur.
5. Bir sonraki faza geç.

İşlem sırasında önemli teknik kararlar gerektiğinde öncelikle mevcut mimariyi, güvenliği, geriye uyumluluğu ve sürdürülebilirliği esas al.

Yıkıcı veya sistem genelinde yetki gerektiren gerçek işlemler için açık kullanıcı onayı bekle. Bunun dışındaki güvenli geliştirme, refactoring, mock test, dokümantasyon ve paket hazırlığı çalışmalarını gereksiz onaylarla kesintiye uğratma.

Bir faz mevcut ortamda doğrulanamıyorsa nedenini belgele ve güvenli şekilde yapılabilecek diğer çalışmalara devam et.

Öncelik, mevcut uygulamayı gerçekten çalışan, güvenli, profesyonel, sürdürülebilir ve yayınlanabilir bir Linux masaüstü yönetim merkezine dönüştürmektir.

Nihai ürün yalnızca Zorin OS üzerinde kişisel kullanım amacıyla geliştirilmiş küçük bir yardımcı araç gibi görünmemelidir. Kendi teknik mimarisine, açık kaynak geliştirme süreçlerine, test altyapısına, güvenlik modeline, paketleme sistemine ve diğer uygulamalarla tanımlı entegrasyon sözleşmelerine sahip bağımsız bir yazılım projesi olmalıdır.