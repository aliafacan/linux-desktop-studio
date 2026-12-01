# Zorin Desktop Studio — Güç Yönetimi (Power Management) Modülü

## 1. Kapsam ve Yetenekler

Güç Yönetimi modülü (`studio/power/` ve `studio/ui/pages/power_page.py`) aşağıdaki işlevleri sağlar:

- **D-Bus `org.freedesktop.login1.Manager` Sorgusu**: `CanHibernate`, `CanHybridSleep` ve `CanSuspendThenHibernate` yeteneklerini salt okunur olarak sorgular.
- **Sistem Hazırlık Denetimi**:
  - **RAM ve Swap**: `/proc/meminfo` ve `/proc/swaps` üzerinden RAM/swap kapasitesi ve yalnızca `zram` kullanımı uyarısı.
  - **Secure Boot**: `mokutil --sb-state` veya `/sys/firmware/efi/efivars/SecureBoot-*` üzerinden durum tespiti.
  - **Kernel Resume Parametreleri**: `/proc/cmdline` (`resume=`, `resume_offset=`), `/sys/power/state` ve `/sys/power/disk` denetimi.
  - **NVIDIA Güç Servisleri**: `nvidia-hibernate.service`, `nvidia-suspend.service`, `nvidia-resume.service` etkinlik kontrolü.
- **Hibernate Status Button Eklentisi (`hibernate-status@dromi`)**:
  - Kurulu GNOME Shell sürümü (`gnome-shell --version`) ile uyumluluk denetimi.
  - Kurma, etkinleştirme, devre dışı bırakma ve kaldırma işlemleri.
  - **Lisans Uyumu**: Eklenti **GPL-2.0** lisanslı harici açık kaynak bileşen (`https://github.com/arelange/gnome-shell-extension-hibernate-status`) olarak çalışma zamanında kullanıcı dizinine (`~/.local/share/gnome-shell/extensions/hibernate-status@dromi`) kurulur; MIT lisanslı Desktop Studio kod tabanına GPL-2.0 kaynak kodu kopyalanmaz.
- **Kapsamlı Polkit İzinleri (`studio/power/polkit_manager.py`)**:
  - Kullanıcı onayıyla `/etc/polkit-1/rules.d/85-zorin-desktop-studio-hibernate.rules` kuralını oluşturur.
  - Yalnızca **aktif (`subject.active`), yerel (`subject.local`) ve yetkili (`sudo`/`adm`/`wheel` grubundaki hedef kullanıcı)** oturumlara izin verir ve tek tıkla kaldırılabilir.
- **Gelişmiş Yapılandırma ve Geri Alma (`studio/power/advanced_config.py`)**:
  - Swap, `/etc/default/grub` (`resume=UUID=...`, `resume_offset=...`) ve `/etc/initramfs-tools/conf.d/resume` değişiklikleri **asla otomatik uygulanmaz**.
  - Her değişiklik öncesi `~/.local/share/zorin-desktop-studio/power-backups/` altında zaman damgalı yedek alınır ve **Son Yedeği Geri Al** ile geri yüklenebilir.
- **Güvenlik**: Kullanıcı onayı olmadan gerçek hazırda bekletme (`systemctl hibernate` / `hybrid-sleep` / `suspend-then-hibernate`) başlatılmaz.
