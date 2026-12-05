/* Managed by Zorin Desktop Studio. No system extension is replaced. */
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as ModalDialog from 'resource:///org/gnome/shell/ui/modalDialog.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const CONFIG = GLib.build_filenamev([GLib.get_user_config_dir(), 'zorin-desktop-studio', 'lock-power.json']);
const ACTIONS = { hibernate: ['Hibernate', 'Hazırda Beklet'], reboot: ['Reboot', 'Yeniden Başlat'], poweroff: ['PowerOff', 'Gücü Kapat'] };

export default class LockPowerExtension extends Extension {
    enable() {
        this._enabled = true;
        this._items = [];
        this._busy = false;
        this._generation = 0;
        this._cancellables = new Set();
        this._confirmationDialog = null;
        this._sessionId = Main.sessionMode.connect('updated', () => this._sync());
        this._sync();
    }

    disable() {
        this._enabled = false;
        if (this._sessionId) Main.sessionMode.disconnect(this._sessionId);
        this._sessionId = 0;
        this._generation++;
        this._cancelPending();
        this._closeConfirmation(false);
        this._busy = false;
        this._removeItems();
    }

    _config() {
        try {
            const [ok, bytes] = GLib.file_get_contents(CONFIG);
            const value = ok ? JSON.parse(new TextDecoder().decode(bytes)) : null;
            return value && typeof value === 'object' && value.schema_version === 1 && value.enabled === true ? value : null;
        } catch (_) { return null; }
    }

    _menu() { return Main.panel.statusArea.quickSettings?._system?._systemItem?.menu ?? null; }

    _newCancellable() {
        const cancellable = new Gio.Cancellable();
        this._cancellables.add(cancellable);
        return cancellable;
    }

    _finishCancellable(cancellable) { this._cancellables.delete(cancellable); }

    _cancelPending() {
        for (const cancellable of this._cancellables) cancellable.cancel();
        this._cancellables.clear();
    }

    _proxy(cancellable, callback) {
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
            'org.freedesktop.login1', '/org/freedesktop/login1', 'org.freedesktop.login1.Manager',
            cancellable,
            (_source, result) => {
                try { callback(null, Gio.DBusProxy.new_for_bus_finish(result)); }
                catch (error) { callback(error, null); }
            });
    }

    _capability(proxy, action, cancellable, callback) {
        const method = `Can${ACTIONS[action][0]}`;
        proxy.call(method, null, Gio.DBusCallFlags.NONE, -1, cancellable, (_source, result) => {
            try { callback(null, proxy.call_finish(result).deepUnpack()[0] === 'yes'); }
            catch (error) { callback(error, false); }
        });
    }

    _sync() {
        this._removeItems();
        this._cancelPending();
        const settings = this._config();
        const menu = this._menu();
        if (!this._enabled || !settings || !menu || !Main.sessionMode.isLocked) return;
        const generation = ++this._generation;
        for (const action of Object.keys(ACTIONS))
            if (settings[action] === true) this._queryAndAdd(menu, action, settings, generation);
    }

    _queryAndAdd(menu, action, settings, generation) {
        const cancellable = this._newCancellable();
        this._proxy(cancellable, (error, proxy) => {
            if (error || !this._enabled || generation !== this._generation || !Main.sessionMode.isLocked) {
                this._finishCancellable(cancellable);
                return;
            }
            this._capability(proxy, action, cancellable, (_capabilityError, available) => {
                this._finishCancellable(cancellable);
                if (!this._enabled || generation !== this._generation || !Main.sessionMode.isLocked) return;
                if (this._existingAction(menu, action)) return;
                const item = new PopupMenu.PopupMenuItem(settings.labels?.[action] ?? ACTIONS[action][1]);
                item._lockPowerAction = action;
                const confirmationAvailable = this._secureConfirmationAvailable();
                const usable = available && confirmationAvailable;
                item.setSensitive(usable);
                item.actor.reactive = usable;
                if (!available) item.actor.set_tooltip_text('Bu işlem sistem tarafından kullanılamıyor.');
                else if (!confirmationAvailable) item.actor.set_tooltip_text('Güvenli onay iletişim kutusu kullanılamıyor.');
                item.actor.add_style_class_name('destructive-action');
                item.connect('activate', () => this._invoke(action));
                menu.addMenuItem(item, 0);
                this._items.push(item);
            });
        });
    }

    _existingAction(menu, action) {
        const children = typeof menu._getMenuItems === 'function' ? menu._getMenuItems() : [];
        return children.some(item => item._lockPowerAction === action || item.label?.text === ACTIONS[action][1] || item.label?.text === action);
    }

    _invoke(action) {
        if (this._busy || !this._enabled || !Main.sessionMode.isLocked || !this._secureConfirmationAvailable()) return;
        this._busy = true;
        const generation = this._generation;
        const cancellable = this._newCancellable();
        this._proxy(cancellable, (error, proxy) => {
            if (error || !this._enabled || generation !== this._generation || !Main.sessionMode.isLocked) {
                this._finishCancellable(cancellable);
                this._busy = false;
                return;
            }
            this._capability(proxy, action, cancellable, (_capabilityError, available) => {
                if (!available || !this._enabled || generation !== this._generation || !Main.sessionMode.isLocked) {
                    this._finishCancellable(cancellable);
                    this._busy = false;
                    return;
                }
                this._confirm(action, confirmed => {
                    // Re-check immediately before the logind call.  The lock
                    // dialog may have been dismissed while confirmation was open.
                    if (!confirmed || !this._enabled || generation !== this._generation || !Main.sessionMode.isLocked) {
                        this._finishCancellable(cancellable);
                        this._busy = false;
                        return;
                    }
                    proxy.call(ACTIONS[action][0], new GLib.Variant('(b)', [true]), Gio.DBusCallFlags.NONE, -1, cancellable,
                        (_source, result) => {
                            try { proxy.call_finish(result); } catch (_) {}
                            this._finishCancellable(cancellable);
                            this._busy = false;
                        });
                });
            });
        });
    }

    _secureConfirmationAvailable() { return typeof ModalDialog.ModalDialog === 'function'; }

    _confirm(action, callback) {
        if (!this._secureConfirmationAvailable()) { callback(false); return; }
        try {
            const dialog = new ModalDialog.ModalDialog({shellReactive: true});
            this._confirmationDialog = dialog;
            let decided = false;
            const finish = accepted => {
                if (decided) return;
                decided = true;
                if (this._confirmationDialog === dialog) this._confirmationDialog = null;
                dialog.close();
                callback(accepted);
            };
            dialog.setButtons([
                {label: 'İptal', action: () => finish(false)},
                {label: ACTIONS[action][1], action: () => finish(true), default: true},
            ]);
            dialog.open();
        } catch (error) {
            this._confirmationDialog = null;
            console.warn(`Lock Power: secure confirmation unavailable: ${error}`);
            callback(false);
        }
    }

    _closeConfirmation(accepted) {
        const dialog = this._confirmationDialog;
        if (!dialog) return;
        this._confirmationDialog = null;
        dialog.close();
    }

    _removeItems() {
        for (const item of this._items ?? []) item.destroy();
        this._items = [];
    }
}
