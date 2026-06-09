import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import glob

from translator import translate_file, PROVIDERS

# ─── Colours ─────────────────────────────────────────────────────────────────
BG     = "#1a1a2e"
CARD   = "#16213e"
ACCENT = "#e94560"
FG     = "#eaeaea"
FG2    = "#aaaaaa"
ENTRY  = "#0f3460"

BTN_KW = dict(bg=ACCENT, fg="white", activebackground="#c73652",
              activeforeground="white", relief="flat", cursor="hand2",
              font=("Segoe UI", 10, "bold"), padx=12, pady=6)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Paradox Oyun Çevirici")
        self.geometry("720x700")
        self.minsize(720, 700)
        self.resizable(True, True)
        self.configure(bg=BG)

        self._style()
        self._build_ui()

    # ─── ttk Style ───────────────────────────────────────────────────────────

    def _style(self):
        s = ttk.Style()
        s.theme_use("default")
        s.configure("TCombobox", fieldbackground=ENTRY, background=ENTRY,
                    foreground=FG, selectbackground=ACCENT)
        s.map("TCombobox", fieldbackground=[("readonly", ENTRY)],
              foreground=[("readonly", FG)])
        s.configure("TProgressbar", troughcolor=CARD, background=ACCENT, thickness=14)
        s.configure("TScrollbar", background=CARD, troughcolor=CARD,
                    arrowcolor=FG2, bordercolor=CARD)

    # ─── Build UI ────────────────────────────────────────────────────────────

    def _build_ui(self):
        PAD = 14

        tk.Label(self, text="⚔  Paradox Oyun Çevirici", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 16, "bold")).pack(pady=(18, 2))
        tk.Label(self, text="Paradox oyunlarının yerelleştirme dosyalarını Türkçeye çevirir",
                 bg=BG, fg=FG2, font=("Segoe UI", 9)).pack(pady=(0, 12))

        # ── Provider ──
        frame_prov = self._card(PAD)
        tk.Label(frame_prov, text="Çeviri Sağlayıcısı", bg=CARD, fg=FG,
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")

        self.provider_var = tk.StringVar(value=list(PROVIDERS.keys())[0])
        cb_prov = ttk.Combobox(frame_prov, textvariable=self.provider_var,
                               values=list(PROVIDERS.keys()), state="readonly", width=30)
        cb_prov.grid(row=1, column=0, sticky="w", pady=(4, 0))
        cb_prov.bind("<<ComboboxSelected>>", self._on_provider_change)
        frame_prov.columnconfigure(0, weight=1)

        # ── API Key ──
        frame_key = self._card(PAD)
        self.key_label_var = tk.StringVar(value=PROVIDERS[self.provider_var.get()]["key_label"])
        tk.Label(frame_key, textvariable=self.key_label_var, bg=CARD, fg=FG,
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        self.api_key_var = tk.StringVar()
        self.entry_api = tk.Entry(frame_key, textvariable=self.api_key_var, show="*",
                                  bg=ENTRY, fg=FG, insertbackground=FG, relief="flat",
                                  font=("Segoe UI", 10), width=58)
        self.entry_api.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        frame_key.columnconfigure(0, weight=1)
        # Apply initial state based on default provider
        self._on_provider_change()

        # ── Model ──
        frame_model = self._card(PAD)
        tk.Label(frame_model, text="Model", bg=CARD, fg=FG,
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")

        self.model_var = tk.StringVar()
        self.cb_model = ttk.Combobox(frame_model, textvariable=self.model_var,
                                     state="readonly", width=40)
        self.cb_model.grid(row=1, column=0, sticky="w", pady=(4, 0))
        frame_model.columnconfigure(0, weight=1)
        self._on_provider_change()  # set initial state for all widgets

        # ── Dosya / Klasör ──
        frame_files = self._card(PAD)
        tk.Label(frame_files, text="Çevrilecek Dosya / Klasör", bg=CARD, fg=FG,
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        self.path_var = tk.StringVar()
        tk.Entry(frame_files, textvariable=self.path_var, bg=ENTRY, fg=FG,
                 insertbackground=FG, relief="flat", font=("Segoe UI", 10),
                 width=38).grid(row=1, column=0, sticky="ew", pady=(4, 0), padx=(0, 6))
        tk.Button(frame_files, text="Dosya", command=self._pick_file,
                  **BTN_KW).grid(row=1, column=1, pady=(4, 0), padx=(0, 4))
        tk.Button(frame_files, text="Klasör", command=self._pick_folder,
                  **BTN_KW).grid(row=1, column=2, pady=(4, 0))
        frame_files.columnconfigure(0, weight=1)

        # ── Çıktı ──
        frame_out = self._card(PAD)
        tk.Label(frame_out, text="Çıktı Klasörü", bg=CARD, fg=FG,
                 font=("Segoe UI", 9, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        default_out = os.path.join(os.path.expanduser("~"), "Desktop", "CK3_Turkish")
        self.out_var = tk.StringVar(value=default_out)
        tk.Entry(frame_out, textvariable=self.out_var, bg=ENTRY, fg=FG,
                 insertbackground=FG, relief="flat", font=("Segoe UI", 10),
                 width=50).grid(row=1, column=0, sticky="ew", pady=(4, 0), padx=(0, 6))
        tk.Button(frame_out, text="Seç", command=self._pick_out,
                  **BTN_KW).grid(row=1, column=1, pady=(4, 0))
        frame_out.columnconfigure(0, weight=1)

        # ── Progress ──
        self.progress_var = tk.DoubleVar()
        ttk.Progressbar(self, variable=self.progress_var, maximum=100,
                        length=690).pack(fill="x", padx=PAD, pady=(10, 2))
        self.status_var = tk.StringVar(value="Hazır.")
        tk.Label(self, textvariable=self.status_var, bg=BG, fg=FG2,
                 font=("Segoe UI", 9)).pack()

        # ── Log ──
        frame_log = tk.Frame(self, bg=BG)
        frame_log.pack(fill="both", expand=True, padx=PAD, pady=(6, 0))
        self.log = tk.Text(frame_log, bg=CARD, fg="#cccccc", font=("Consolas", 8),
                           relief="flat", state="disabled", height=5)
        sb = ttk.Scrollbar(frame_log, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # ── Başlat ──
        start_kw = {**BTN_KW, "font": ("Segoe UI", 12, "bold"), "padx": 20, "pady": 10}
        self.btn_start = tk.Button(self, text="CEVİRMEYE BAŞLA",
                                   command=self._start, **start_kw)
        self.btn_start.pack(pady=12)

    # ─── Helpers ─────────────────────────────────────────────────────────────

    def _card(self, pad):
        f = tk.Frame(self, bg=CARD, padx=pad, pady=10)
        f.pack(fill="x", padx=pad, pady=3)
        return f

    def _refresh_models(self):
        if not hasattr(self, 'cb_model'):
            return
        prov = self.provider_var.get()
        models = PROVIDERS[prov]["models"]
        has_model = PROVIDERS[prov]["has_model"]
        self.cb_model.configure(values=models)
        if models:
            self.model_var.set(models[0])
        else:
            self.model_var.set("")
        self.cb_model.configure(state="readonly" if has_model else "disabled")

    def _on_provider_change(self, _=None):
        prov = self.provider_var.get()
        info = PROVIDERS[prov]
        if hasattr(self, 'key_label_var'):
            self.key_label_var.set(info["key_label"])
        self._refresh_models()
        if not hasattr(self, 'entry_api'):
            return
        if info.get("has_key", True):
            self.entry_api.configure(state="normal", bg=ENTRY)
        else:
            self.api_key_var.set("")
            self.entry_api.configure(state="disabled", bg="#2a2a4a")

    def _pick_file(self):
        p = filedialog.askopenfilename(
            title="CK3 Yerelleştirme Dosyası",
            filetypes=[("YAML", "*.yml"), ("Tümü", "*.*")])
        if p:
            self.path_var.set(p)

    def _pick_folder(self):
        p = filedialog.askdirectory(title="Klasör Seç")
        if p:
            self.path_var.set(p)

    def _pick_out(self):
        p = filedialog.askdirectory(title="Çıktı Klasörü")
        if p:
            self.out_var.set(p)

    def _log(self, msg: str):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ─── Translation ─────────────────────────────────────────────────────────

    def _start(self):
        api_key  = self.api_key_var.get().strip()
        path     = self.path_var.get().strip()
        out_dir  = self.out_var.get().strip()
        provider = self.provider_var.get()
        model    = self.model_var.get()

        if not api_key and PROVIDERS[provider].get("has_key", True):
            messagebox.showerror("Hata", "Lütfen API anahtarınızı girin.")
            return
        if not path:
            messagebox.showerror("Hata", "Lütfen dosya veya klasör seçin.")
            return

        if os.path.isfile(path):
            files = [path]
        else:
            all_yml = glob.glob(os.path.join(path, "**", "*.yml"), recursive=True)
            # Only translate English source files, skip already-turkish
            files = [
                f for f in all_yml
                if 'l_english' in os.path.basename(f).lower()
                and 'l_turkish' not in os.path.basename(f).lower()
            ]
            # Fallback: if no l_english files found, take all non-turkish ymls
            if not files:
                files = [f for f in all_yml if 'l_turkish' not in os.path.basename(f).lower()]

        if not files:
            messagebox.showwarning("Uyarı", "Seçilen konumda .yml dosyası bulunamadı.")
            return

        self.btn_start.configure(state="disabled")
        self.progress_var.set(0)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

        threading.Thread(
            target=self._run,
            args=(files, out_dir, api_key, provider, model),
            daemon=True,
        ).start()

    def _run(self, files, out_dir, api_key, provider, model):
        total = len(files)
        self._log(f"Sağlayıcı: {provider}  |  Toplam {total} dosya")
        errors = 0

        for idx, filepath in enumerate(files):
            name = os.path.basename(filepath)
            self.status_var.set(f"Çevriliyor: {name}  ({idx+1}/{total})")
            self._log(f"→ {name}")

            def cb(done, tot, _i=idx, _t=total):
                pct = (_i + done / tot) / _t * 100
                self.progress_var.set(pct)

            try:
                out = translate_file(
                    filepath=filepath, output_dir=out_dir,
                    api_key=api_key, provider=provider,
                    model=model, progress_callback=cb,
                )
                self._log(f"   ✓ {os.path.basename(out)}")
            except Exception as e:
                short = str(e)[:120].replace('\n', ' ')
                self._log(f"   ✗ HATA: {short}")
                errors += 1

        self.progress_var.set(100)
        if errors == 0:
            self.status_var.set(f"Tamamlandı! {total} dosya → {out_dir}")
            self._log(f"\nTüm dosyalar tamamlandı. Klasör: {out_dir}")
            messagebox.showinfo("Tamamlandı",
                                f"{total} dosya başarıyla çevrildi.\n\n{out_dir}")
        else:
            self.status_var.set(f"Tamamlandı ({errors} hata)")
            messagebox.showwarning("Kısmi",
                                   f"{total-errors} dosya tamam, {errors} dosyada hata.")
        self.btn_start.configure(state="normal")


if __name__ == "__main__":
    app = App()
    app.mainloop()
