# Mode Baca FSD

Tujuan: ringkasan FSD yang akurat untuk QA. Bukan test case, bukan penilaian mutu (itu mode Review FSD).
Terapkan `references/shared-rules.md`. Baca semua `fsd_*.md` dengan Read (paralel).

## Isi laporan (`report.md`, Markdown)

Tulis satu file dengan Write. Bagian dan urutan:

1. **Ringkasan** — 3-5 kalimat: tujuan fitur dan siapa pemakainya.
2. **Status sumber** — tiap sumber: `Terbaca`/`Sebagian`/`Gagal` (FSD, API Doc, Figma, repo) dan satu kalimat dampak.
3. **Fitur dan modul** — tabel: kode/nomor FSD, nama fitur, deskripsi satu baris.
4. **Role dan hak akses** — tabel role x aksi yang boleh/tidak, bila tertulis.
5. **Alur utama** — langkah bernomor per alur (happy path), lalu alur alternatif/gagal yang tertulis.
6. **Aturan bisnis dan perhitungan** — butir bernomor; rumus ditulis lengkap dengan satuan dan operator persis (`>=` vs `>`).
7. **Field dan data** — tabel: field, tipe/format, wajib, batas, default, sumber (hanya yang tertulis).
8. **Status dan transisi** — daftar status dan perpindahannya.
9. **Integrasi dan sumber lain** — bila API Doc/Figma/repo ada: apa saja yang dicakup, tanpa menyalin kredensial.
10. **Yang tidak tertulis** — daftar singkat hal yang FSD tidak menjelaskan (tanpa menilai; penilaian di Review FSD).

Tiap butir berlabel sumber `[FSD x.y]`. Ringkas, jangan menyalin dokumen. Bagian tanpa isi di FSD ditulis
`Tidak tertulis di FSD`, bukan dihapus dan bukan diisi tebakan. Jangan membuat test case.
