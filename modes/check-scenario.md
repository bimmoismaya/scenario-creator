# Mode Cek Scenario

Tujuan: memvalidasi hasil Generate Scenario. Hanya memeriksa spec buatan Generate (bukan Excel buatan orang lain).
Terapkan `references/shared-rules.md`; aturan tulis ada di `references/writing-rules.md` dan `references/coverage-checklist.md`.

Folder kerja berisi `spec.json` (sudah digabung), `auto_check.md` (pemeriksaan otomatis), dan `fsd_*.md`.
Jangan mengubah spec. Satu-satunya file yang ditulis: `report.md`.

## Langkah
1. Jalankan `check_scenario.py spec.json` persis seperti di prompt, lalu baca `auto_check.md`. Temuan otomatis (duplikat, inventaris tanpa case, mutu) dipakai ulang, tidak ditulis ulang.
2. Baca `spec.json` dan semua FSD.
3. **Kelengkapan terhadap inventaris:** tiap elemen punya case positif dan negatif atau alasan. Cocokkan juga inventaris dengan FSD: elemen FSD yang tidak ada di inventaris = celah.
4. **Duplikat:** case yang menguji hal yang sama dengan kata berbeda.
5. **Kesesuaian dengan FSD:** Expected tiap case (sampel semua case P0 dan P1, lalu acak sisanya) sesuai FSD; operator, angka, istilah persis; label sumber benar; tidak ada nilai spesifik yang tidak ada di FSD.
6. **Aturan penulisan:** satu case satu verifikasi, Expected terukur, scenario tidak memuat detail API, precondition 2-3 baris berisi role/akun, data awal, status, menu awal.

## Isi laporan (`report.md`, Markdown)
1. **Ringkasan** — keputusan (`Layak`, `Layak dengan perbaikan`, `Perlu dibuat ulang`), jumlah temuan per tingkat, alasan satu kalimat.
2. **Temuan** — diurutkan Tinggi, Sedang, Rendah; tiap temuan: jenis, rujukan case (deskripsi persis) dan `[FSD x.y]`, apa yang salah, perbaikan yang disarankan.
3. **Hasil pemeriksaan otomatis** — ringkasan dari `auto_check.md`.
4. **Tidak dicakup** — apa yang tidak diperiksa dan mengapa.

Jangan menyatakan cakupan "lengkap".
