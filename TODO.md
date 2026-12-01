# TODO

Status: selesai (lihat catatan di bawah).

## A. Pisah skill jadi 4 mode

- [x] 1. Pecah `SKILL.md` menjadi 4 skill: Baca FSD, Review FSD, Cek Scenario, Generate Scenario. Aturan bersama (sumber, label, `Perlu verifikasi`) ditaruh di satu tempat dan dipakai ulang.
- [x] 2. Tambah pilihan mode di form (`app/static/index.html`, `app/static/main.js`) dan di `JobForm` (`app/jobs.py`, `app/server.py`). User memilih sendiri; hanya mode yang sesuai dengan input yang tersedia yang aktif.
- [x] 3. Atur perilaku sesuai input yang diupload:
  - [x] Hanya FSD/PRD: prompt diarahkan untuk menggali FSD semaksimal mungkin. Figma dan API dianggap kosong tanpa `Perlu verifikasi` berlebihan.
  - [x] FSD/PRD + Figma + API Doc: semua skill dipakai, termasuk pemeriksaan lintas sumber (FSD vs Figma vs API).
- [x] 4. Pecah `app/prompt.py` per mode. Tiap mode punya prompt dan daftar tool sendiri di `app/runner.py`.
- [x] 5. Output tiap mode:
  - [x] Baca FSD, Review FSD, Cek Scenario: laporan Markdown, tampil di UI dan bisa diunduh.
  - [x] Generate: Excel.
  - [x] Sesuaikan `app/finalize.py` dan endpoint unduh.

## B. Isi tiap skill

- [x] 6. Baca FSD: ringkasan fitur, role, alur, aturan bisnis, field, status, dengan label sumber.
- [x] 7. Review FSD: temuan ambiguitas, kontradiksi, bagian yang kurang, dan pertanyaan untuk PO/BA, diurutkan per risiko. Bila Figma/API ada, tambah ketidaksesuaian antarsumber.
- [x] 8. Cek Scenario: validasi hasil Generate (kelengkapan terhadap inventaris elemen, duplikat, kesesuaian dengan FSD), keluaran laporan teks. Hasil Generate otomatis ikut dicek. Pastikan bisa dijalankan terpisah terhadap job lama.
- [x] 9. Generate (revisi):
  - [x] Scenario tidak mencantumkan API (endpoint, method, payload, status code). API Doc tetap dipakai sebagai bahan analisis.
  - [x] Pre-condition lebih detail tapi ringkas: role/akun, data awal, status, menu/posisi awal. Maksimal sekitar 2-3 baris.
  - [x] Perbarui `references/writing-rules.md` dan `references/coverage-checklist.md`.

## C. Hapus Bug List

- [x] 10. Hapus sheet Bug List dari `assets/template.xlsx`.
- [x] 11. Hapus `bugs` dari spec, `scripts/build_scenario.py`, `assets/examples/example_spec.json`, `references/template-format.md`.
- [x] 12. Hapus bagian bug dari `app/prompt.py`, `app/finalize.py`, `tests/ui_mock_server.py`, README, SKILL.
- [x] 13. Cek sheet Statistic; perbaiki rumus yang merujuk Bug List.

## D. Tes dan dokumentasi

- [x] 14. Perbarui tes yang menyebut bug (`tests/test_finalize.py`, `tests/test_build_scenario.py`). Tambah tes untuk pemilihan mode, input FSD-saja, dan output laporan.
- [x] 15. Perbarui README dan `tests/fake_claude.py` untuk mode baru. Jalankan seluruh tes.

## Asumsi (konfirmasi)

- "Tanpa mencantumkan api" = scenario tidak memuat detail API, tetapi API Doc tetap dibaca.
- Cek Scenario hanya memvalidasi hasil Generate, bukan Excel buatan orang lain.
- Sheet Analisa dan Statistic tetap ada.

## Catatan

- Empat skill diwujudkan sebagai satu skill `qa-scenario` dengan `modes/*.md` dan `references/shared-rules.md`, supaya pemasangan symlink tetap satu.
- Kolom `Bug ID (Refer To)` di sheet Skenario dipertahankan; yang dihapus hanya sheet Bug List.
