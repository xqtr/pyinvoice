#!/usr/bin/env python3

import csv
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import urwid


# =========================================================
# CONFIGURATION
# =========================================================

PRODUCTS_FILE = "products.csv"
CLIENTS_FILE = "clients.csv"
INVOICE_DIR = "invoices"

DEFAULT_VAT_RATE = Decimal("24.00")
DEFAULT_GLOBAL_DISCOUNT = Decimal("0.00")

SKU_WIDTH = 12
DESCRIPTION_WIDTH = 30
QTY_WIDTH = 8
PRICE_WIDTH = 8
DISCOUNT_WIDTH = 6
TOTAL_WIDTH = 8

EMPTY_CLIENT = {'code':'0000','name':'None','Address':'','city':'','VAT_num':'','VAT':'24'}


# =========================================================
# HELPERS
# =========================================================

def money(value):
    return Decimal(str(value)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def safe_decimal(value, default="0"):
    try:
        return Decimal(
            str(value).strip().replace(",", ".")
        )
    except (InvalidOperation, ValueError):
        return Decimal(default)


def valid_percentage(value):
    return Decimal("0") <= value <= Decimal("100")


def load_csv(filename, key):
    data = {}

    if not os.path.exists(filename):
        return data

    with open(
        filename,
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:
            code = row.get(key, "").strip().upper()

            if code:
                data[code] = row

    return data


# =========================================================
# COLORS
# =========================================================

PALETTE = [
    ("title", "white,bold", "dark gray"),
    ("header", "white,bold", "dark cyan"),
    ("normal", "light gray", "black"),
    ("selected", "white,bold", "dark gray"),
    ("total", "brown", "black"),
    ("footer", "white", "dark gray"),
    ("error", "light red,bold", "black"),
    ("info", "light cyan", "black"),
    ("client", "light gray", "black"),
    ("summary", "light green", "black"),
    ("cell_normal", "light gray", "black"),
    ("cell_focused", "black,bold", "yellow"),
]


# =========================================================
# EDITABLE CELL
# =========================================================

class CellEdit(urwid.Edit):

    def __init__(
        self,
        app,
        row,
        column,
        edit_text="",
        numeric=False
    ):

        super().__init__(
            edit_text=edit_text,
            align="right" if numeric else "left",
            wrap="clip"
        )

        self.app = app
        self.row = row
        self.column = column
        self.numeric = numeric

        self.replace_on_type = False

    def activate(self):
        self.replace_on_type = self.numeric

    def keypress(self, size, key):

        # Replace existing numeric value on first typed character.
        if self.replace_on_type:

            if len(key) == 1 and key.isprintable():

                self.set_edit_text("")
                self.set_edit_pos(0)

                self.replace_on_type = False

        # Commit before navigation.
        if key in ("tab", "enter"):

            if not self.row.commit():
                return None

            self.app.navigate(1)
            return None

        if key == "shift tab":

            if not self.row.commit():
                return None

            self.app.navigate(-1)
            return None

        if key == "up":

            self.app.move_row(-1)
            return None

        if key == "down":

            self.app.move_row(1)
            return None

        if key == "left" and self.edit_pos == 0:

            if not self.row.commit():
                return None

            self.app.navigate(-1)
            return None

        if key == "right" and self.edit_pos == len(self.edit_text):

            if not self.row.commit():
                return None

            self.app.navigate(1)
            return None

        return super().keypress(size, key)


# =========================================================
# INVOICE ROW
# =========================================================

class InvoiceRow:

    def __init__(self, app):

        self.app = app

        self.sku = ""
        self.name = ""

        self.quantity = Decimal("1")
        self.price = Decimal("0.00")
        self.discount = Decimal("0.00")

        self.sku_edit = CellEdit(
            app, self, 0,
            edit_text=""
        )

        self.description_widget = urwid.Text("")

        self.quantity_edit = CellEdit(
            app, self, 1,
            edit_text="1",
            numeric=True
        )

        self.price_edit = CellEdit(
            app, self, 2,
            edit_text="0.00",
            numeric=True
        )

        self.discount_edit = CellEdit(
            app, self, 3,
            edit_text="0.00",
            numeric=True
        )

        self.total_widget = urwid.Text(
            "0.00",
            align="right"
        )

        self.cell_widgets = [
            urwid.AttrMap(self.sku_edit, "cell_normal", "cell_focused"),
            urwid.AttrMap(self.description_widget, "cell_normal", "cell_focused"),
            urwid.AttrMap(self.quantity_edit, "cell_normal", "cell_focused"),
            urwid.AttrMap(self.price_edit, "cell_normal", "cell_focused"),
            urwid.AttrMap(self.discount_edit, "cell_normal", "cell_focused"),
            urwid.AttrMap(self.total_widget, "cell_normal", "cell_focused"),
        ]
        
        self.columns = urwid.Columns(
            [
                ("given", SKU_WIDTH, self.cell_widgets[0]),
                ("given", DESCRIPTION_WIDTH, self.cell_widgets[1]),
                ("given", QTY_WIDTH, self.cell_widgets[2]),
                ("given", PRICE_WIDTH, self.cell_widgets[3]),
                ("given", DISCOUNT_WIDTH, self.cell_widgets[4]),
                ("given", TOTAL_WIDTH, self.cell_widgets[5]),
            ],
            dividechars=1
        )

        self.widget = urwid.AttrMap(
            self.columns,
            "normal",
            focus_map="selected"
        )

    # -----------------------------------------------------
    # PRODUCT LOOKUP
    # -----------------------------------------------------

    def lookup_product(self):

        code = self.sku_edit.edit_text.strip().upper()

        if not code:

            self.sku = ""
            self.name = ""

            self.description_widget.set_text("")

            return True

        product = self.app.products.get(code)

        if not product:

            self.app.set_status(
                f"Product not found: {code}",
                error=True
            )

            self.description_widget.set_text(
                "Unknown SKU"
            )

            return False

        self.sku = code

        self.name = product.get("name", "")

        self.description_widget.set_text(
            self.name
        )

        self.price = money(
            safe_decimal(
                product.get("price", "0")
            )
        )

        self.price_edit.set_edit_text(
            f"{self.price:.2f}"
        )

        self.app.set_status(
            f"Product loaded: {self.name}"
        )

        return True

    # -----------------------------------------------------
    # COMMIT
    # -----------------------------------------------------

    def commit(self):

        code = self.sku_edit.edit_text.strip().upper()

        if code and code != self.sku:

            if not self.lookup_product():
                return False

        elif not code:

            self.sku = ""
            self.name = ""

            self.description_widget.set_text("")

        quantity = safe_decimal(
            self.quantity_edit.edit_text,
            default="-1"
        )

        if quantity <= 0:

            self.app.set_status(
                "Quantity must be greater than zero.",
                error=True
            )

            return False

        price = safe_decimal(
            self.price_edit.edit_text,
            default="-1"
        )

        if price < 0:

            self.app.set_status(
                "Price cannot be negative.",
                error=True
            )

            return False

        discount = safe_decimal(
            self.discount_edit.edit_text,
            default="-1"
        )

        if not valid_percentage(discount):

            self.app.set_status(
                "Item discount must be between 0 and 100%.",
                error=True
            )

            return False

        self.quantity = quantity
        self.price = money(price)
        self.discount = discount

        self.quantity_edit.set_edit_text(
            str(self.quantity)
        )

        self.price_edit.set_edit_text(
            f"{self.price:.2f}"
        )

        self.discount_edit.set_edit_text(
            f"{self.discount:.2f}"
        )

        self.update_total()

        return True

    # -----------------------------------------------------
    # CALCULATIONS
    # -----------------------------------------------------

    def get_gross(self):

        quantity = safe_decimal(
            self.quantity_edit.edit_text,
            default="0"
        )

        price = safe_decimal(
            self.price_edit.edit_text,
            default="0"
        )

        return money(quantity * price)

    def get_discount_amount(self):

        gross = self.get_gross()

        discount = safe_decimal(
            self.discount_edit.edit_text,
            default="0"
        )

        return money(
            gross * discount / Decimal("100")
        )

    def get_total(self):

        gross = self.get_gross()

        discount_amount = self.get_discount_amount()

        return money(
            gross - discount_amount
        )

    def update_total(self):

        total = self.get_total()

        self.total_widget.set_text(
            f"{total:.2f}"
        )

        self.app.update_totals()


# =========================================================
# MAIN APPLICATION
# =========================================================

class InvoiceApp:

    def __init__(self):

        self.products = load_csv(
            PRODUCTS_FILE,
            "sku"
        )

        self.clients = load_csv(
            CLIENTS_FILE,
            "code"
        )

        self.rows = []

        self.current_row = 0
        self.current_column = 0

        self.selected_client = EMPTY_CLIENT


        self.vat_rate = DEFAULT_VAT_RATE

        self.global_discount_rate = DEFAULT_GLOBAL_DISCOUNT

        self.invoice_number = datetime.now().strftime(
            "%Y%m%d-%H%M%S"
        )

        self.loop = None
        self.loop_started = False

        self.frame = None

        self.status_text = urwid.Text("Ready")

        self.client_text = urwid.Text(
            "No client selected"
        )

        self.subtotal_text = urwid.Text(
            "Gross subtotal: 0.00",
            align="right"
        )

        self.item_discount_text = urwid.Text(
            "Item discounts: 0.00",
            align="right"
        )

        self.after_item_discount_text = urwid.Text(
            "After item discounts: 0.00",
            align="right"
        )

        self.global_discount_text = urwid.Text(
            "Global discount: 0.00",
            align="right"
        )

        self.taxable_text = urwid.Text(
            "Taxable amount: 0.00",
            align="right"
        )

        self.vat_text = urwid.Text(
            "VAT: 0.00",
            align="right"
        )

        self.grand_total_text = urwid.Text(
            "TOTAL: 0.00",
            align="right"
        )

        os.makedirs(
            INVOICE_DIR,
            exist_ok=True
        )

    # -----------------------------------------------------
    # BUILD SCREEN
    # -----------------------------------------------------

    def build_screen(self):

        title = urwid.AttrMap(
            urwid.Text(
                "  INVOICE GENERATOR",
                align="center"
            ),
            "title"
        )

        client_box = urwid.AttrMap(
            urwid.LineBox(
                self.client_text,
                title="Client",
                title_align="left",
                title_attr= "total"
            ),
            "client"
        )

        headings = urwid.Columns(
            [
                ("given", SKU_WIDTH,
                 urwid.Text("SKU")),

                ("given", DESCRIPTION_WIDTH,
                 urwid.Text("DESCRIPTION")),

                ("given", QTY_WIDTH,
                 urwid.Text("QTY", align="right")),

                ("given", PRICE_WIDTH,
                 urwid.Text("PRICE", align="right")),

                ("given", DISCOUNT_WIDTH,
                 urwid.Text("DISC %", align="right")),

                ("given", TOTAL_WIDTH,
                 urwid.Text("TOTAL", align="right")),
            ],
            dividechars=1
        )

        header = urwid.AttrMap(
            headings,
            "header"
        )

        self.row_walker = urwid.SimpleFocusListWalker([])

        self.listbox = urwid.ListBox(
            self.row_walker
        )

        self.body = urwid.Pile(
            [
                ("pack", title),
                ("pack", client_box),
                ("pack", header),
                self.listbox
            ]
        )

        totals = urwid.Pile(
            [
                self.subtotal_text,
                self.item_discount_text,
                self.after_item_discount_text,
                self.global_discount_text,
                self.taxable_text,
                self.vat_text,
                urwid.AttrMap(
                    self.grand_total_text,
                    "total"
                )
            ]
        )

        footer = urwid.AttrMap(
            urwid.Text(
                " ^A:Add | ^D:Del | ^O:Save | "
                "^N:New | ^F:Client | ^T:VAT/Discount | ^X:Exit"
            ),
            "footer"
        )

        bottom = urwid.Pile(
            [
                totals,
                ("pack", self.status_text),
                ("pack", footer)
            ]
        )

        self.frame = urwid.Frame(
            self.body,
            footer=bottom
        )

    # -----------------------------------------------------
    # REFRESH
    # -----------------------------------------------------

    def refresh(self):

        self.row_walker.clear()

        for row in self.rows:
            self.row_walker.append(row.widget)

        if self.rows:

            self.current_row = min(
                self.current_row,
                len(self.rows) - 1
            )

            self.current_column = min(
                self.current_column,
                3
            )

            self.row_walker.set_focus(
                self.current_row
            )

        self.update_totals()

    # -----------------------------------------------------
    # ADD ROW
    # -----------------------------------------------------

    def add_row(self):

        row = InvoiceRow(self)

        self.rows.append(row)

        self.refresh()

        self.focus_cell(
            len(self.rows) - 1,
            0
        )

        self.set_status("New item added.")

    # -----------------------------------------------------
    # DELETE ROW
    # -----------------------------------------------------

    def delete_row(self):

        if not self.rows:
            return

        self.rows.pop(self.current_row)

        if not self.rows:
            self.add_row()
            return

        self.current_row = min(
            self.current_row,
            len(self.rows) - 1
        )

        self.refresh()

        self.focus_cell(
            self.current_row,
            0
        )

        self.set_status("Item deleted.")

    # -----------------------------------------------------
    # FOCUS CELL
    # -----------------------------------------------------

    def focus_cell(self, row_index, column_index):

        if not self.rows:
            return

        row_index = max(
            0,
            min(row_index, len(self.rows) - 1)
        )

        column_index = max(
            0,
            min(column_index, 3)
        )

        self.current_row = row_index
        self.current_column = column_index

        self.row_walker.set_focus(
            row_index
        )

        row = self.rows[row_index]

        # Actual positions in urwid.Columns:
        # SKU = 0
        # Quantity = 2
        # Price = 3
        # Discount = 4

        # Editable column positions in the grid
        positions = [0, 2, 3, 4]

        for a in range(len(self.rows)):
            rrow = self.rows[a]
            for cell in rrow.cell_widgets:
                cell.set_attr_map({None: "normal"})
        
        # Reset previous cell color
        for cell in row.cell_widgets:
            cell.set_attr_map({None: "selected"})
        
        # Highlight the focused cell
        focused_cell = row.cell_widgets[positions[column_index]]
        focused_cell.set_attr_map({None: "cell_focused"})
        
        row.columns.focus_position = positions[column_index]

        cell = [
            row.sku_edit,
            row.quantity_edit,
            row.price_edit,
            row.discount_edit
        ][column_index]

        cell.activate()

        # IMPORTANT: Do not draw before the event loop starts.
        if self.loop is not None and self.loop_started:
            self.loop.draw_screen()

    # -----------------------------------------------------
    # INITIAL FOCUS CALLBACK
    # -----------------------------------------------------

    def initial_focus(self, loop, user_data):

        self.loop_started = True

        self.focus_cell(0, 0)

    # -----------------------------------------------------
    # NAVIGATION
    # -----------------------------------------------------

    def navigate(self, direction):

        new_column = self.current_column + direction
        new_row = self.current_row

        if new_column >= 4:

            new_column = 0
            new_row += 1

        elif new_column < 0:

            new_column = 3
            new_row -= 1

        if new_row >= len(self.rows):

            self.add_row()
            return

        new_row = max(
            0,
            min(new_row, len(self.rows) - 1)
        )

        self.focus_cell(
            new_row,
            new_column
        )

    def move_row(self, direction):

        new_row = self.current_row + direction

        new_row = max(
            0,
            min(new_row, len(self.rows) - 1)
        )

        self.focus_cell(
            new_row,
            self.current_column
        )

    # -----------------------------------------------------
    # TOTAL CALCULATIONS
    # -----------------------------------------------------

    def calculate_totals(self):

        gross_subtotal = Decimal("0.00")

        item_discounts = Decimal("0.00")

        for row in self.rows:

            gross_subtotal += row.get_gross()

            item_discounts += row.get_discount_amount()

        gross_subtotal = money(gross_subtotal)

        item_discounts = money(item_discounts)

        after_item_discount = money(
            gross_subtotal - item_discounts
        )

        global_discount = money(
            after_item_discount
            * self.global_discount_rate
            / Decimal("100")
        )

        taxable_amount = money(
            after_item_discount - global_discount
        )

        vat_amount = money(
            taxable_amount
            * self.vat_rate
            / Decimal("100")
        )

        grand_total = money(
            taxable_amount + vat_amount
        )

        return {
            "gross_subtotal": gross_subtotal,
            "item_discounts": item_discounts,
            "after_item_discount": after_item_discount,
            "global_discount": global_discount,
            "taxable_amount": taxable_amount,
            "vat_amount": vat_amount,
            "grand_total": grand_total,
        }

    def update_totals(self):

        totals = self.calculate_totals()

        self.subtotal_text.set_text(
            f"Gross subtotal: {totals['gross_subtotal']:.2f}"
        )

        self.item_discount_text.set_text(
            f"Item discounts: -{totals['item_discounts']:.2f}"
        )

        self.after_item_discount_text.set_text(
            f"After item discounts: "
            f"{totals['after_item_discount']:.2f}"
        )

        self.global_discount_text.set_text(
            f"Global discount ({self.global_discount_rate}%): "
            f"-{totals['global_discount']:.2f}"
        )

        self.taxable_text.set_text(
            f"Taxable amount: {totals['taxable_amount']:.2f}"
        )

        self.vat_text.set_text(
            f"VAT ({self.vat_rate}%): "
            f"{totals['vat_amount']:.2f}"
        )

        self.grand_total_text.set_text(
            f"TOTAL: {totals['grand_total']:.2f}"
        )

    # -----------------------------------------------------
    # VAT AND GLOBAL DISCOUNT SETTINGS - F7
    # -----------------------------------------------------

    def edit_invoice_settings(self):

        vat_edit = urwid.Edit(
            "VAT rate (%): ",
            edit_text=str(self.vat_rate)
        )

        discount_edit = urwid.Edit(
            "Global discount (%): ",
            edit_text=str(self.global_discount_rate)
        )

        instructions = urwid.Text(
            "Enter percentages between 0 and 100.\n"
            "Press Enter to apply or Esc to cancel."
        )

        pile = urwid.Pile(
            [
                instructions,
                vat_edit,
                discount_edit
            ]
        )

        prompt = urwid.LineBox(
            urwid.Filler(
                pile,
                valign="middle"
            ),
            title="Invoice Settings",
            title_align="left",
            title_attr= "selected"
        )

        self.loop.widget = urwid.Overlay(
            prompt,
            self.frame,
            align="center",
            width=55,
            valign="middle",
            height=11
        )

        # Initially focus the VAT field.
        def prompt_input(key):

            if key == "tab":

                # Switch between the two fields.
                if pile.focus_position == 1:
                    pile.focus_position = 2
                else:
                    pile.focus_position = 1

                self.loop.draw_screen()
                return

            if key == "enter":

                vat = safe_decimal(
                    vat_edit.edit_text,
                    default="-1"
                )

                discount = safe_decimal(
                    discount_edit.edit_text,
                    default="-1"
                )

                if not valid_percentage(vat):

                    self.set_status(
                        "VAT must be between 0 and 100%.",
                        error=True
                    )

                    return

                if not valid_percentage(discount):

                    self.set_status(
                        "Global discount must be between 0 and 100%.",
                        error=True
                    )

                    return

                self.vat_rate = vat
                self.global_discount_rate = discount

                self.update_totals()

                self.set_status(
                    "Invoice settings updated."
                )

                self.close_prompt()

            elif key == "esc":

                self.close_prompt()

        self.loop.unhandled_input = prompt_input

    # -----------------------------------------------------
    # CLIENT SELECTION - F6
    # -----------------------------------------------------

    def select_client(self):

        edit = urwid.Edit("Client code: ")

        instructions = urwid.Text(
            "Enter a client code and press Enter.\n"
            "Press Esc to cancel."
        )

        prompt = urwid.LineBox(
            urwid.Filler(
                urwid.Pile(
                    [
                        instructions,
                        edit
                    ]
                ),
                valign="middle"
            ),
            title="Select client",
            title_align="left",
            title_attr= "selected"
        )

        self.loop.widget = urwid.Overlay(
            prompt,
            self.frame,
            align="center",
            width=50,
            valign="middle",
            height=9
        )

        def prompt_input(key):

            if key == "enter":

                code = edit.edit_text.strip().upper()

                client = self.clients.get(code)

                if client:

                    self.selected_client = client

                    name = client.get("name", "")
                    address = client.get("address", "")
                    city = client.get("city", "")
                    vat_number = client.get("VAT_num", "")

                    self.client_text.set_text(
                        f"{code}  {name}  | "
                        f"{address}, {city}  | "
                        f"VAT: {vat_number}"
                    )

                    #self.set_status(
                    #    f"Client selected: {name}"
                    #)

                    self.close_prompt()

                else:

                    self.set_status(
                        f"Client not found: {code}",
                        error=True
                    )
                    self.selected_client = EMPTY_CLIENT
                    edit.set_edit_text("")

            elif key == "esc":

                self.close_prompt()

        self.loop.unhandled_input = prompt_input

    # -----------------------------------------------------
    # CLOSE DIALOG
    # -----------------------------------------------------

    def close_prompt(self):

        self.loop.widget = self.frame

        self.loop.unhandled_input = self.handle_input

        self.loop.draw_screen()

    # -----------------------------------------------------
    # SAVE INVOICE
    # -----------------------------------------------------

    def save_invoice(self):

        if not self.selected_client:
            self.set_status(
                "Select a client first using ^F.",
                error=True
            )
            return

        valid_rows = []

        for row in self.rows:

            if not row.sku_edit.edit_text.strip():
                continue

            if not row.commit():
                return

            valid_rows.append(row)

        if not valid_rows:

            self.set_status(
                "There are no invoice items.",
                error=True
            )

            return

        totals = self.calculate_totals()

        filename = os.path.join(
            INVOICE_DIR,
            f"invoice_{self.invoice_number}.txt"
        )

        client = self.selected_client

        with open(
            filename,
            "w",
            encoding="utf-8"
        ) as file:

            file.write(
                f"INVOICE {self.invoice_number}\n"
            )

            file.write(
                f"Date: {datetime.now():%d/%m/%Y %H:%M}\n\n"
            )

            file.write(
                f"Client: {client.get('name', '')}\n"
            )

            file.write(
                f"Address: {client.get('address', '')}\n"
            )

            file.write(
                f"City: {client.get('city', '')}\n"
            )

            file.write(
                f"VAT Number: {client.get('VAT_num', '')}\n\n"
            )

            file.write(
                f"VAT rate: {self.vat_rate}%\n"
            )

            file.write(
                f"Global discount: "
                f"{self.global_discount_rate}%\n\n"
            )

            file.write("-" * 105 + "\n")

            file.write(
                f"{'SKU':<12}"
                f"{'Description':<30}"
                f"{'Qty':>8}"
                f"{'Price':>12}"
                f"{'Disc %':>10}"
                f"{'Total':>14}\n"
            )

            file.write("-" * 105 + "\n")

            for row in valid_rows:

                file.write(
                    f"{row.sku:<12}"
                    f"{row.name[:30]:<30}"
                    f"{str(row.quantity):>8}"
                    f"{row.price:>12.2f}"
                    f"{row.discount:>10.2f}"
                    f"{row.get_total():>14.2f}\n"
                )

            file.write("-" * 105 + "\n\n")

            file.write(
                f"Gross subtotal: "
                f"{totals['gross_subtotal']:.2f}\n"
            )

            file.write(
                f"Item discounts: "
                f"-{totals['item_discounts']:.2f}\n"
            )

            file.write(
                f"After item discounts: "
                f"{totals['after_item_discount']:.2f}\n"
            )

            file.write(
                f"Global discount "
                f"({self.global_discount_rate}%): "
                f"-{totals['global_discount']:.2f}\n"
            )

            file.write(
                f"Taxable amount: "
                f"{totals['taxable_amount']:.2f}\n"
            )

            file.write(
                f"VAT ({self.vat_rate}%): "
                f"{totals['vat_amount']:.2f}\n"
            )

            file.write(
                f"TOTAL: "
                f"{totals['grand_total']:.2f}\n"
            )

        self.set_status(
            f"Invoice saved: {filename}"
        )

    # -----------------------------------------------------
    # NEW INVOICE
    # -----------------------------------------------------

    def new_invoice(self):

        self.rows.clear()

        self.selected_client = None

        self.vat_rate = DEFAULT_VAT_RATE

        self.global_discount_rate = DEFAULT_GLOBAL_DISCOUNT

        self.client_text.set_text(
            "No client selected"
        )

        self.invoice_number = datetime.now().strftime(
            "%Y%m%d-%H%M%S"
        )

        self.refresh()

        self.add_row()

        self.set_status(
            "New invoice created."
        )

    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------

    def set_status(self, message, error=False):

        attribute = "error" if error else "info"

        self.status_text.set_text(
            (attribute, message)
        )

    # -----------------------------------------------------
    # GLOBAL KEY HANDLER
    # -----------------------------------------------------

    def handle_input(self, key):

        if key == "ctrl x":

            raise urwid.ExitMainLoop()

        elif key == "ctrl left":
            self.focus_cell(self.current_row,0)
        elif key == "ctrl right":
                    self.focus_cell(self.current_row,3)
        elif key == "ctrl up":
                    self.focus_cell(0,self.current_column)
        elif key == "ctrl down":
                    self.focus_cell(len(self.rows)-1,self.current_column)

        elif key == "ctrl a":

            self.add_row()

        elif key == "ctrl d":

            self.delete_row()

        elif key == "ctrl o":

            self.save_invoice()

        elif key == "ctrl n":

            self.new_invoice()

        elif key == "ctrl f":

            self.select_client()

        elif key == "ctrl t":

            self.edit_invoice_settings()

        elif key == "esc":

            self.set_status("Ready")

    # -----------------------------------------------------
    # RUN
    # -----------------------------------------------------

    def run(self):

        self.build_screen()

        # Create first row before starting Urwid.
        self.add_row()

        self.loop = urwid.MainLoop(
            self.frame,
            palette=PALETTE,
            unhandled_input=self.handle_input
        )

        # Defer initial focus until the event loop is running.
        self.loop.set_alarm_in(
            0,
            self.initial_focus
        )

        self.loop.run()


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    app = InvoiceApp()
    app.run()