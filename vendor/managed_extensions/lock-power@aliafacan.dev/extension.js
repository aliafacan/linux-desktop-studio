/* Managed by Zorin Desktop Studio. No system extension is replaced. */
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const UUID = 'lock-power@aliafacan.dev';
const CONFIG = GLib.build_filenamev([GLib.get_user_config_dir(), 'zorin-desktop-studio', 'lock-power.json']);

export default class LockPowerExtension extends Extension {
    enable() {
        this._items = [];
        this._sessionId = Main.sessionMode.connect('updated', () => this._sync());
        this._sync();
    }

    disable() {
        if (this._sessionId) Main.sessionMode.disconnect(this._sessionId);
        this._sessionId = 0;
        this._removeItems();
    }

    _config() {
        try {
            const [ok, bytes] = GLib.file_get_contents(CONFIG);
            if (ok) return JSON.parse(new TextDecoder().decode(bytes));
        } catch (_) { /* A missing or invalid config means disabled. */ }
        return {};
    }

    _sync() {
        this._removeItems();
        const settings = this._config();
        if (!Main.sessionMode.isLocked || !settings.enabled) return;
        const menu = Main.panel.statusArea.quickSettings?._system?._systemItem?.menu;
        if (!menu) return;
        for (const action of ['hibernate', 'reboot', 'poweroff']) {
            if (!settings[action]) continue;
            const capability = settings.capabilities?.[action] ?? 'no';
            const available = capability === 'yes';
            const item = new PopupMenu.PopupMenuItem(settings.labels?.[action] ?? action);
            item._lockPowerAction = action;
            item.setSensitive(available);
            item.actor.reactive = available;
            item.actor.add_style_class_name('destructive-action');
            if (capability !== 'yes') item.setOrnament(PopupMenu.Ornament.NONE);
            item.connect('activate', () => {
                if (capability !== 'yes') return;
                const proxy = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
                    'org.freedesktop.login1', '/org/freedesktop/login1', 'org.freedesktop.login1.Manager', null);
                const method = action === 'hibernate' ? 'Hibernate' : action === 'reboot' ? 'Reboot' : 'PowerOff';
                proxy.call_sync(method, new GLib.Variant('(b)', [true]), Gio.DBusCallFlags.NONE, -1, null);
            });
            menu.addMenuItem(item, 0);
            this._items.push(item);
        }
    }

    _removeItems() {
        for (const item of this._items ?? []) item.destroy();
        this._items = [];
    }
}
