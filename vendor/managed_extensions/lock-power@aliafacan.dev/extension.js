/* Managed by Zorin Desktop Studio. No system extension is replaced. */
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const CONFIG = GLib.build_filenamev([GLib.get_user_config_dir(), 'zorin-desktop-studio', 'lock-power.json']);
const ACTIONS = { hibernate: ['Hibernate', 'Hazırda Beklet'], reboot: ['Reboot', 'Yeniden Başlat'], poweroff: ['PowerOff', 'Gücü Kapat'] };

export default class LockPowerExtension extends Extension {
    enable() {
        this._items = [];
        this._busy = false;
        this._generation = 0;
        this._sessionId = Main.sessionMode.connect('updated', () => this._sync());
        this._sync();
    }

    disable() {
        if (this._sessionId) Main.sessionMode.disconnect(this._sessionId);
        this._sessionId = 0;
        this._generation++;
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

    _proxy(callback) {
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
            'org.freedesktop.login1', '/org/freedesktop/login1', 'org.freedesktop.login1.Manager', null,
            (_source, result) => {
                try { callback(null, Gio.DBusProxy.new_for_bus_finish(result)); }
                catch (error) { callback(error, null); }
            });
    }

    _capability(proxy, action, callback) {
        const method = `Can${ACTIONS[action][0]}`;
        proxy.call(method, null, Gio.DBusCallFlags.NONE, -1, null, (_source, result) => {
            try { callback(null, proxy.call_finish(result).deepUnpack()[0] === 'yes'); }
            catch (error) { callback(error, false); }
        });
    }

    _sync() {
        this._removeItems();
        const settings = this._config();
        const menu = this._menu();
        if (!settings || !menu || !Main.sessionMode.isLocked) return;
        const generation = ++this._generation;
        for (const action of Object.keys(ACTIONS))
            if (settings[action] === true) this._queryAndAdd(menu, action, settings, generation);
    }

    _queryAndAdd(menu, action, settings, generation) {
        this._proxy((error, proxy) => {
            if (error || generation !== this._generation || !Main.sessionMode.isLocked) return;
            this._capability(proxy, action, (_capabilityError, available) => {
                if (generation !== this._generation || !Main.sessionMode.isLocked) return;
                if (this._existingAction(menu, action)) return;
                const item = new PopupMenu.PopupMenuItem(settings.labels?.[action] ?? ACTIONS[action][1]);
                item._lockPowerAction = action;
                item.setSensitive(available);
                item.actor.reactive = available;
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
        if (this._busy || !Main.sessionMode.isLocked) return;
        this._busy = true;
        this._proxy((error, proxy) => {
            if (error) { this._busy = false; return; }
            this._capability(proxy, action, (_capabilityError, available) => {
                if (!available) { this._busy = false; return; }
                proxy.call(ACTIONS[action][0], new GLib.Variant('(b)', [true]), Gio.DBusCallFlags.NONE, -1, null,
                    (_source, result) => { try { proxy.call_finish(result); } catch (_) {} this._busy = false; });
            });
        });
    }

    _removeItems() {
        for (const item of this._items ?? []) item.destroy();
        this._items = [];
    }
}
