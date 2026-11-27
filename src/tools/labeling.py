from tkinter import Tk, Menu, Canvas, Toplevel, Button, Label, filedialog, messagebox, Frame, Scrollbar, PanedWindow
from PIL import Image, ImageTk
import os
import time
import csv

CROP_SIZE = 64
HALF = CROP_SIZE // 2
PREVIEW_SCALE = 4  # 400%
PREVIEW_SIZE = CROP_SIZE * PREVIEW_SCALE
PREVIEW_SCALE_MAIN = 2  # 200%
PREVIEW_SIZE_MAIN = CROP_SIZE * PREVIEW_SCALE_MAIN  # 128

# Ensure compatible resampling constant for different Pillow versions
try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:
    try:
        RESAMPLE = Image.LANCZOS
    except AttributeError:
        RESAMPLE = Image.BICUBIC

class LabelingApp:
    def __init__(self, root):
        self.root = root
        root.title("ラベリングツール")
        self.image = None
        self.photo = None
        self.image_path = None

        # Menubar: add "ファイル" and new "表示" menu with toggles
        menubar = Menu(root)
        filemenu = Menu(menubar, tearoff=0)
        filemenu.add_command(label="画像を開く", command=self.open_image)
        menubar.add_cascade(label="ファイル", menu=filemenu)

        # Display menu with toggles
        self.show_border = True
        self.show_filename = True
        viewmenu = Menu(menubar, tearoff=0)
        viewmenu.add_checkbutton(label="枠線を表示する", onvalue=True, offvalue=False, variable=None,
                                 command=lambda: self.toggle_view("border"))
        viewmenu.add_checkbutton(label="ファイル名を表示する", onvalue=True, offvalue=False, variable=None,
                                 command=lambda: self.toggle_view("filename"))
        # Because we cannot use tkinter IntVar here inline without storing, create checks manually below
        menubar.add_cascade(label="表示", menu=viewmenu)

        root.config(menu=menubar)

        # Layout: PanedWindow left=image, right=preview (resizable sash)
        self.paned = PanedWindow(root, orient="horizontal")
        self.paned.pack(fill="both", expand=True)

        # Left: canvas container
        self.canvas_container = Frame(self.paned)
        self.canvas = Canvas(self.canvas_container, cursor="cross", bg="gray")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.on_click)
        self.paned.add(self.canvas_container, minsize=200)

        # Right: preview container (will contain a vertical paned window split valid/Invalid)
        self.preview_frame = Frame(self.paned, width=320)
        self.paned.add(self.preview_frame, minsize=150)
        Label(self.preview_frame, text="Preview", font=("Arial", 12, "bold")).pack(pady=(6,4), anchor="n")

        # Vertical paned for valid / Invalid so user can adjust height (half/half by default)
        self.preview_paned_vertical = PanedWindow(self.preview_frame, orient="vertical")
        self.preview_paned_vertical.pack(fill="both", expand=True)

        # valid area (scrollable)
        self.valid_container = Frame(self.preview_paned_vertical)
        Label(self.valid_container, text="valid").pack(anchor="w", padx=6)
        self.preview_valid_frame = self.create_scroll_area(self.valid_container)
        self.preview_paned_vertical.add(self.valid_container, minsize=100)

        # Invalid area (scrollable)
        self.invalid_container = Frame(self.preview_paned_vertical)
        Label(self.invalid_container, text="Invalid").pack(anchor="w", padx=6)
        self.preview_invalid_frame = self.create_scroll_area(self.invalid_container)
        self.preview_paned_vertical.add(self.invalid_container, minsize=100)

        # image management
        self.original_image = None   # 元画像（実際のピクセル）
        self.display_image = None    # 表示用にリサイズした画像
        self.scale = 1.0             # display = original * scale
        # store references to preview thumbnails to avoid GC
        self.preview_refs = {}
        # currently selected preview container
        self.selected_preview = None
        # context menu for preview items
        self.preview_menu = Menu(self.root, tearoff=0)
        self.preview_menu.add_command(label="削除", command=self.delete_preview)

        # annotations storage: list of dicts {fname, folder, bbox}
        self.annotations = []

        # bind resize events: when panes or window resize, update display
        self.paned.bind("<Configure>", lambda e: self.update_display_image())
        self.root.bind("<Configure>", lambda e: self.update_display_image())

        # create view toggles with IntVars so menu state persists
        from tkinter import IntVar
        self._view_border_var = IntVar(value=1)
        self._view_name_var = IntVar(value=1)
        # re-create view menu with proper variables
        viewmenu.delete(0, "end")
        viewmenu.add_checkbutton(label="枠線を表示する", variable=self._view_border_var, command=self._on_view_toggle)
        viewmenu.add_checkbutton(label="ファイル名を表示する", variable=self._view_name_var, command=self._on_view_toggle)

    def open_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:
            messagebox.showerror("エラー", f"画像を開けません: {e}")
            return

        # keep original full-size
        self.original_image = img
        self.image_path = path

        # initial scale limit (cap) to avoid extremely large display
        max_w, max_h = 1280, 720
        w, h = img.size
        # initial scale (will be refined in update_display_image)
        self.scale = min(max_w / w, max_h / h, 1.0)
        # create initial display image
        disp_w, disp_h = int(w * self.scale), int(h * self.scale)
        self.display_image = img.resize((disp_w, disp_h), RESAMPLE) if self.scale < 1.0 else img

        # create photo and place in canvas
        self.photo = ImageTk.PhotoImage(self.display_image)
        self.canvas.delete("all")
        self.canvas.config(scrollregion=(0,0,self.photo.width(), self.photo.height()))
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        # refresh preview pane and annotations
        self.refresh_previews()
        self.refresh_annotations()

    def on_click(self, event):
        if self.original_image is None or self.display_image is None:
            return
        x_disp, y_disp = event.x, event.y
        disp_w, disp_h = self.display_image.size
        if x_disp < 0 or y_disp < 0 or x_disp >= disp_w or y_disp >= disp_h:
            return
        try:
            scale = float(self.scale) if self.scale else 1.0
        except:
            scale = 1.0
        x = int(x_disp / scale)
        y = int(y_disp / scale)
        w, h = self.original_image.size
        if x - HALF < 0 or y - HALF < 0 or x + HALF > w or y + HALF > h:
            messagebox.showwarning("範囲外", "画像の範囲外です。中心から32ピクセル以上の位置をクリックしてください。")
            return
        crop = self.original_image.crop((x - HALF, y - HALF, x + HALF, y + HALF))
        self.open_dialog(crop, center=(x, y))

    def open_dialog(self, crop_image, center=None):
        dialog = Toplevel(self.root)
        dialog.title("ラベルを選択")
        # Preview (scaled)
        preview = crop_image.resize((PREVIEW_SIZE, PREVIEW_SIZE), Image.NEAREST)
        preview_photo = ImageTk.PhotoImage(preview)
        lbl = Label(dialog, image=preview_photo)
        lbl.image = preview_photo  # keep ref
        lbl.pack(padx=10, pady=10)

        btn_frame = Canvas(dialog, height=1)  # spacer container
        btn_frame.pack(fill="x", padx=10, pady=(0,10))

        def save_and_close(folder_name):
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "datasets"))
            target_dir = os.path.join(base_dir, folder_name)
            os.makedirs(target_dir, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            fname = f"{folder_name}_{ts}_{int(time.time()*1000)%1000}.png"
            full_path = os.path.join(target_dir, fname)
            try:
                crop_image.save(full_path)
            except Exception as e:
                messagebox.showerror("保存エラー", f"保存に失敗しました: {e}")
                return
            # save annotation to CSV (use original-image coords)
            if center:
                x, y = center
                x1, y1, x2, y2 = x - HALF, y - HALF, x + HALF, y + HALF
                csv_path = os.path.join(target_dir, "annotations.csv")
                write_header = not os.path.exists(csv_path)
                try:
                    with open(csv_path, "a", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        if write_header:
                            writer.writerow(["filename","x1","y1","x2","y2"])
                        writer.writerow([fname, x1, y1, x2, y2])
                except Exception as e:
                    messagebox.showwarning("CSV保存警告", f"注釈の保存に失敗しました: {e}")
            # update previews and annotations after save
            try:
                self.refresh_previews()
                self.refresh_annotations()
            except:
                pass
            messagebox.showinfo("保存完了", f"保存しました:\n{full_path}")
            dialog.destroy()

        b_ok = Button(dialog, text="正常", width=10, command=lambda: save_and_close("valid"))
        b_ng = Button(dialog, text="異常", width=10, command=lambda: save_and_close("Invalid"))
        b_cancel = Button(dialog, text="キャンセル", width=10, command=dialog.destroy)
        b_ok.pack(side="left", padx=8, pady=6)
        b_ng.pack(side="left", padx=8, pady=6)
        b_cancel.pack(side="left", padx=8, pady=6)

        dialog.transient(self.root)
        dialog.grab_set()
        self.root.wait_window(dialog)

    def create_scroll_area(self, parent):
        """Create a vertical-scrollable area inside parent and return the inner frame to pack items into."""
        container = Frame(parent)
        container.pack(fill="both", expand=True)

        canvas = Canvas(container)  # allow it to expand vertically
        vbar = Scrollbar(container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)

        vbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = Frame(canvas)
        # create window inside canvas
        canvas.create_window((0, 0), window=inner, anchor="nw")

        # keep references for later resizing / scroll control
        def _on_config(event, c=canvas):
            c.configure(scrollregion=c.bbox("all"))
        inner.bind("<Configure>", _on_config)

        # mousewheel support when cursor is over canvas
        def _on_enter(e, c=canvas):
            c.bind_all("<MouseWheel>", lambda ev: c.yview_scroll(int(-ev.delta/120), "units"))
        def _on_leave(e, c=canvas):
            c.unbind_all("<MouseWheel>")
        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)

        # store references so we can query canvas/inner sizes later if needed
        inner._container_canvas = canvas
        inner._container = container

        # return the inner frame where items should be added
        return inner

    def update_display_image(self):
        # Calculate available size for canvas_container and scale display image accordingly.
        if self.original_image is None:
            return
        # available size in canvas container
        avail_w = max(100, self.canvas_container.winfo_width())
        avail_h = max(100, self.canvas_container.winfo_height())
        ow, oh = self.original_image.size
        # prioritize image size: scale down only if image exceeds available; else keep original (but still cap to 1280x720)
        cap_w, cap_h = 1280, 720
        target_w = min(ow, cap_w, avail_w)
        target_h = min(oh, cap_h, avail_h)
        scale = min(target_w / ow, target_h / oh, 1.0)
        self.scale = scale
        if scale < 1.0:
            disp_w, disp_h = int(ow * scale), int(oh * scale)
            self.display_image = self.original_image.resize((disp_w, disp_h), RESAMPLE)
        else:
            self.display_image = self.original_image
        # update canvas image
        self.photo = ImageTk.PhotoImage(self.display_image)
        self.canvas.delete("all")
        self.canvas.config(scrollregion=(0,0,self.photo.width(), self.photo.height()))
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        # redraw annotations
        self.refresh_annotations()

    def _on_view_toggle(self):
        self.show_border = bool(self._view_border_var.get())
        self.show_filename = bool(self._view_name_var.get())
        self.refresh_annotations()

    def toggle_view(self, what):
        # backward-compatible placeholder if called elsewhere
        if what == "border":
            self.show_border = not self.show_border
        elif what == "filename":
            self.show_filename = not self.show_filename
        self.refresh_annotations()

    def refresh_previews(self):
        # Rebuild previews for valid and Invalid folders
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "datasets"))
        mapping = [("valid", self.preview_valid_frame), ("Invalid", self.preview_invalid_frame)]
        padding = 8
        for label, frame in mapping:
            for w in frame.winfo_children():
                w.destroy()
            target_dir = os.path.join(base_dir, label)
            if not os.path.isdir(target_dir):
                continue
            files = sorted([f for f in os.listdir(target_dir) if os.path.isfile(os.path.join(target_dir, f))])
            thumbs = []
            # determine number of columns based on available width of the frame area
            frame_width = frame.winfo_width() or (self.preview_frame.winfo_width() // 2) or (PREVIEW_SIZE_MAIN*2 + 16)
            # ensure reasonable measurement including padding
            col_width = PREVIEW_SIZE_MAIN + padding
            cols = max(1, frame_width // col_width)
            for i, fname in enumerate(files):
                path = os.path.join(target_dir, fname)
                try:
                    im = Image.open(path).convert("RGB")
                except:
                    continue
                im = im.resize((PREVIEW_SIZE_MAIN, PREVIEW_SIZE_MAIN), Image.NEAREST)
                photo = ImageTk.PhotoImage(im)
                thumbs.append(photo)

                container = Frame(frame, bd=1, relief="flat")
                container.filepath = path
                container.fname = fname
                container.folder = label

                lbl_img = Label(container, image=photo)
                lbl_img.image = photo
                lbl_img.pack()
                lbl_name = Label(container, text=fname, wraplength=PREVIEW_SIZE_MAIN)
                lbl_name.pack()

                container.bind("<Button-1>", lambda e, c=container: self.select_preview(c))
                lbl_img.bind("<Button-1>", lambda e, c=container: self.select_preview(c))
                lbl_name.bind("<Button-1>", lambda e, c=container: self.select_preview(c))

                container.bind("<Button-3>", lambda e, c=container: self.show_preview_menu(e, c))
                lbl_img.bind("<Button-3>", lambda e, c=container: self.show_preview_menu(e, c))
                lbl_name.bind("<Button-3>", lambda e, c=container: self.show_preview_menu(e, c))

                r = i // cols
                ccol = i % cols
                container.grid(row=r, column=ccol, padx=4, pady=4, sticky="n")
            self.preview_refs[label] = thumbs

    def refresh_annotations(self):
        # load annotations from both CSVs and draw on canvas (scaled)
        self.annotations.clear()
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "datasets"))
        for label in ("valid","Invalid"):
            csv_path = os.path.join(base_dir, label, "annotations.csv")
            if not os.path.isfile(csv_path):
                continue
            try:
                with open(csv_path, newline="", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        try:
                            fname = row.get("filename") or row.get("file") or ""
                            x1 = int(row.get("x1",0))
                            y1 = int(row.get("y1",0))
                            x2 = int(row.get("x2",0))
                            y2 = int(row.get("y2",0))
                        except:
                            continue
                        item = {"fname": fname, "folder": label, "bbox": (x1,y1,x2,y2)}
                        self.annotations.append(item)
            except:
                continue
        # remove previous annotation drawings
        self.canvas.delete("annotation")
        try:
            scale = float(self.scale) if self.scale else 1.0
        except:
            scale = 1.0
        selected_fname = getattr(self.selected_preview, "fname", None) if self.selected_preview else None
        selected_folder = getattr(self.selected_preview, "folder", None) if self.selected_preview else None
        for idx, ann in enumerate(self.annotations):
            x1,y1,x2,y2 = ann["bbox"]
            sx1, sy1, sx2, sy2 = int(x1*scale), int(y1*scale), int(x2*scale), int(y2*scale)
            # choose color: selected > blue, else red for Invalid, green for valid
            if selected_fname == ann["fname"] and selected_folder == ann["folder"]:
                outline_color = "blue"
            else:
                outline_color = "red" if ann["folder"]=="Invalid" else "green"
            # draw rectangle only if show_border enabled
            if self.show_border:
                self.canvas.create_rectangle(sx1, sy1, sx2, sy2, outline=outline_color, width=2, tags=("annotation",))
            # draw filename only if show_filename enabled
            if self.show_filename:
                self.canvas.create_text(sx1+4, sy1+10, text=ann["fname"], anchor="w", fill="yellow", font=("Arial",8), tags=("annotation",))

    def select_preview(self, container):
        # clear previous
        if self.selected_preview is not None and self.selected_preview.winfo_exists():
            try:
                self.selected_preview.config(relief="flat", bd=1)
            except:
                pass
        # set new
        self.selected_preview = container
        try:
            container.config(relief="solid", bd=2)
        except:
            pass
        # when a preview is selected, refresh annotations to highlight corresponding box
        self.refresh_annotations()

    def show_preview_menu(self, event, container):
        # store which item is targeted and show context menu
        self.selected_preview = container
        # position menu at mouse pointer
        try:
            self.preview_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.preview_menu.grab_release()

    def delete_preview(self):
        # delete the selected preview file (with confirmation)
        if not self.selected_preview:
            return
        path = getattr(self.selected_preview, "filepath", None)
        fname = getattr(self.selected_preview, "fname", None)
        folder = getattr(self.selected_preview, "folder", None)
        if not path or not os.path.isfile(path):
            messagebox.showwarning("削除エラー", "ファイルが見つかりません。")
            return
        ok = messagebox.askyesno("削除確認", f"以下のファイルを削除しますか？\n{path}")
        if not ok:
            return
        try:
            os.remove(path)
        except Exception as e:
            messagebox.showerror("削除エラー", f"削除に失敗しました: {e}")
            return
        # remove annotation lines from CSV if present
        if folder:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "datasets"))
            csv_path = os.path.join(base_dir, folder, "annotations.csv")
            if os.path.isfile(csv_path):
                try:
                    rows = []
                    with open(csv_path, newline="", encoding="utf-8") as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            if row.get("filename") != fname:
                                rows.append(row)
                    # rewrite CSV
                    with open(csv_path, "w", newline="", encoding="utf-8") as f:
                        if rows:
                            writer = csv.DictWriter(f, fieldnames=["filename","x1","y1","x2","y2"])
                            writer.writeheader()
                            writer.writerows(rows)
                        else:
                            # no rows left: remove file
                            f.close()
                            os.remove(csv_path)
                except:
                    pass
        self.selected_preview = None
        self.refresh_previews()
        self.refresh_annotations()


if __name__ == "__main__":
    root = Tk()
    app = LabelingApp(root)
    root.mainloop()