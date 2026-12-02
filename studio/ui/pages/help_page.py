"""Offline Help & About Center page controller."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from constants import APP_ICON_NAME, APP_VERSION
from studio.help.catalog import HELP_TOPICS, HelpTopic, get_help_topic
from studio.ui.components import section_title
from studio.ui.presentation import StudioPageHeader


class HelpPageController:
    """GTK3 controller for the offline Help & About Center."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._selected_id = HELP_TOPICS[0].id
        self._topic_rows: dict[str, Gtk.ListBoxRow] = {}
        self.search_text = ""
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        self.header = StudioPageHeader(
            self._tr("Yardım ve Hakkında", "Help & About"),
            self._tr(
                "Zorin Desktop Studio kullanım rehberleri, teknik sınırlar ve proje bilgileri.",
                "Zorin Desktop Studio user guides, technical limits, and project information.",
            ),
        )
        self.container.pack_start(self.header, False, False, 0)

        # Compact product identity & project links card
        id_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        id_card.get_style_context().add_class("ds-surface")
        logo = Gtk.Image.new_from_icon_name(APP_ICON_NAME, Gtk.IconSize.DIALOG)
        logo.set_pixel_size(40)
        id_card.pack_start(logo, False, False, 0)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        self.product_title = Gtk.Label(label=f"Zorin Desktop Studio v{APP_VERSION} · MIT", xalign=0)
        self.product_title.get_style_context().add_class("ds-section-title")
        self.product_desc = Gtk.Label(
            label=self._tr(
                "Bağımsız açık kaynak Linux masaüstü ve sistem yönetim merkezi (Ali Afacan). Resmi Zorin OS ürünü değildir.",
                "Independent open-source Linux desktop and system management center (Ali Afacan). Not an official Zorin OS product.",
            ),
            xalign=0,
            wrap=True,
        )
        self.product_desc.get_style_context().add_class("ds-secondary-text")
        info.pack_start(self.product_title, False, False, 0)
        info.pack_start(self.product_desc, False, False, 0)
        id_card.pack_start(info, True, True, 0)

        links_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        links_box.set_valign(Gtk.Align.CENTER)
        for tr_lbl, en_lbl, url in (
            ("Kaynak Kodu", "Source Code", "https://github.com/aliafacan/zorin-desktop-studio"),
            ("Sorun Bildir", "Report Issue", "https://github.com/aliafacan/zorin-desktop-studio/issues"),
            ("Lisans (MIT)", "License (MIT)", "https://github.com/aliafacan/zorin-desktop-studio/blob/main/LICENSE"),
        ):
            btn = Gtk.LinkButton.new_with_label(url, self._tr(tr_lbl, en_lbl))
            links_box.pack_start(btn, False, False, 0)
        id_card.pack_end(links_box, False, False, 0)
        self.container.pack_start(id_card, False, False, 0)

        # Master-detail offline reader
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_vexpand(True)
        paned.set_position(310)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Yardım konusu ara…", "Search help topics…"))
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.container.pack_start(self.search_entry, False, False, 0)

        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        list_scroll.set_size_request(260, 260)
        self.topic_list = Gtk.ListBox()
        self.topic_list.get_style_context().add_class("kit-list-card")
        self.topic_list.get_style_context().add_class("ds-surface")
        self.topic_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.topic_list.connect("row-selected", self._on_topic_selected)
        list_scroll.add(self.topic_list)
        paned.pack1(list_scroll, resize=False, shrink=True)

        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.detail_box.get_style_context().add_class("ds-surface")
        self.detail_box.set_margin_start(12)
        detail_scroll.add(self.detail_box)
        paned.pack2(detail_scroll, resize=True, shrink=True)

        self.container.pack_start(paned, True, True, 0)
        self._populate_topics()

    def _populate_topics(self) -> None:
        for ch in list(self.topic_list.get_children()):
            self.topic_list.remove(ch)
        self._topic_rows.clear()
        query = self.search_text.casefold()
        topics = [
            topic for topic in HELP_TOPICS
            if not query or query in " ".join((topic.title_tr, topic.title_en, topic.summary_tr, topic.summary_en)).casefold()
        ]
        for topic in topics:
            row = Gtk.ListBoxRow()
            row._topic_id = topic.id  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            box.set_margin_start(10)
            box.set_margin_end(10)
            icon = Gtk.Image.new_from_icon_name(topic.icon_name, Gtk.IconSize.MENU)
            icon.set_pixel_size(18)
            box.pack_start(icon, False, False, 0)
            lbl = Gtk.Label(label=self._tr(topic.title_tr, topic.title_en), xalign=0)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(lbl, True, True, 0)
            row.add(box)
            self.topic_list.add(row)
            self._topic_rows[topic.id] = row
        self.topic_list.show_all()
        if not topics:
            empty = Gtk.ListBoxRow()
            empty.add(Gtk.Label(label=self._tr("Eşleşen yardım konusu yok.", "No matching help topics."), xalign=0))
            self.topic_list.add(empty)
            self.topic_list.show_all()
            self._render_topic(HELP_TOPICS[0])
            return
        target_row = self._topic_rows.get(self._selected_id) or self._topic_rows[topics[0].id]
        self.topic_list.select_row(target_row)

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip()
        self._populate_topics()

    def _on_topic_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        topic = get_help_topic(getattr(row, "_topic_id", ""))
        if topic is not None:
            self._selected_id = topic.id
            self._render_topic(topic)

    def _render_topic(self, topic: HelpTopic) -> None:
        for ch in list(self.detail_box.get_children()):
            self.detail_box.remove(ch)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        title = Gtk.Label(label=self._tr(topic.title_tr, topic.title_en), xalign=0)
        title.get_style_context().add_class("ds-page-title")
        head.pack_start(title, True, True, 0)
        if topic.route_key and topic.route_key != "help":
            jump_btn = Gtk.Button(label=self._tr("İlgili Sayfaya Git", "Open Feature Page"))
            jump_btn.get_style_context().add_class("suggested-action")
            jump_btn.set_valign(Gtk.Align.CENTER)
            jump_btn.connect("clicked", lambda _b, rk=topic.route_key: self.window._navigate_to(rk))
            head.pack_end(jump_btn, False, False, 0)
        self.detail_box.pack_start(head, False, False, 0)

        summary = Gtk.Label(label=self._tr(topic.summary_tr, topic.summary_en), xalign=0, wrap=True)
        summary.get_style_context().add_class("ds-secondary-text")
        self.detail_box.pack_start(summary, False, False, 0)

        for tr_sec, en_sec, tr_body, en_body in (
            ("Amaç", "Purpose", topic.purpose_tr, topic.purpose_en),
            ("Nasıl Kullanılır", "How to Use", topic.usage_tr, topic.usage_en),
            ("Gereken İzinler", "Required Permissions", topic.permissions_tr, topic.permissions_en),
            ("Teknik Sınırlamalar", "Technical Limitations", topic.limitations_tr, topic.limitations_en),
            ("Güvenlik Notları", "Security Notes", topic.security_tr, topic.security_en),
        ):
            self.detail_box.pack_start(section_title(self._tr(tr_sec, en_sec)), False, False, 0)
            body = Gtk.Label(label=self._tr(tr_body, en_body), xalign=0, wrap=True, selectable=True)
            self.detail_box.pack_start(body, False, False, 0)
        self.detail_box.show_all()

    def open_topic(self, topic_id: str) -> None:
        row = self._topic_rows.get(topic_id)
        if row is not None:
            self.topic_list.select_row(row)

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Yardım ve Hakkında", "Help & About"),
            self._tr(
                "Zorin Desktop Studio kullanım rehberleri, teknik sınırlar ve proje bilgileri.",
                "Zorin Desktop Studio user guides, technical limits, and project information.",
            ),
        )
        self.search_entry.set_placeholder_text(self._tr("Yardım konusu ara…", "Search help topics…"))
        self.product_desc.set_text(
            self._tr(
                "Bağımsız açık kaynak Linux masaüstü ve sistem yönetim merkezi (Ali Afacan). Resmi Zorin OS ürünü değildir.",
                "Independent open-source Linux desktop and system management center (Ali Afacan). Not an official Zorin OS product.",
            )
        )
        self._populate_topics()
