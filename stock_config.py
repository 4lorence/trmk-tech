"""Имена таблиц и разделов задаёт сервер. Ввод из запроса сюда не попадает."""
from dataclasses import dataclass

from config import WAREHOUSE_SHEETS


@dataclass(frozen=True)
class Store:
    code: str
    title: str
    categories: tuple
    moves: str
    notes: str
    counts: str
    size_cookie: str

    @property
    def cards(self):
        return self.code + "_cards"

    @property
    def photos(self):
        return "unit_photos" if self.code == "warehouse" else "tech_photos"

    @property
    def path(self):
        return "/uchet/" + self.code.replace("_", "-")


TECH = Store("tech_warehouse", "Склад ТЭЧ", ("основной", "31.40", "гуманитарная помощь"),
             "tech_warehouse_moves", "tech_item_notes", "tech_counts", "tech_size")
UNIT = Store("warehouse", "Склад подразделения", tuple(short for _, short, _ in WAREHOUSE_SHEETS),
             "unit_moves", "unit_notes", "unit_counts", "warehouse_size")
