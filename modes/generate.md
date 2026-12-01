# Mode Generate Scenario

Mengubah dokumen fitur menjadi file skenario sprint testing format perusahaan (Statistic, Skenario, Analisa).
Terapkan `references/shared-rules.md`. Nilai utamanya ada di analisa: skenario yang hanya menyalin FSD tidak
menangkap bug di celah antar dokumen.

## 1. Penamaan dan scope
- Nama file `Scenario Sprint {test} Testing ({dev}).xlsx`, doc number `TC-{dev}/{test}-{tahun}-1`; keduanya diisi server.
- Scope default SELURUH FSD. Judul fitur hanya label. Batasi hanya bila `scope_note` menyebut pembatasan eksplisit.
- Setiap elemen di inventaris wajib punya minimal satu case; jangan menggabungkan elemen demi memangkas jumlah.

## 2. Sumber dan validasi
Baca sumber (`references/sources-and-access.md`), tetapkan status tiap sumber. Perilaku menurut input (lihat shared-rules):
FSD saja = gali FSD maksimal; FSD + Figma + API Doc = periksa lintas sumber.
- Butir FSD kosong/ambigu: ke Analisa sebagai pertanyaan, bukan case.
- Nilai dibutuhkan tapi tidak ada: Analisa kategori `Nilai hilang` + placeholder `<NAMA_NILAI>`.
- Sumber utama (FSD) gagal: semua case berlabel `[Usulan]`.

## 3. API Doc hanya bahan analisa
Scenario **tidak mencantumkan API**: tanpa endpoint, method HTTP, payload, header, atau status code, di
deskripsi, langkah, Expected, maupun Notes. Turunkan perilaku dari API Doc menjadi perilaku yang terlihat user
atau data (mis. "pesan validasi muncul", "data tersimpan di tabel X"). Aturan, field, dan batas dari API Doc tetap
dipakai untuk analisa dan menentukan Expected. Label sumbernya `[API Doc]` tanpa path. Platform `API` jangan dipakai.

## 4. Inventaris elemen
Pecah fitur menjadi elemen: halaman/tab, field form, tabel/list, card/angka, tombol aksi, proses async/event,
perhitungan, aturan akses. Simpan di spec sebagai `inventory`:
`{"element": "...", "kind": "field|tabel|tombol|...", "cases": ["<desc case persis>", ...], "reason": "<alasan bila tanpa positif/negatif>"}`.
Tiap elemen punya case positif dan negatif, atau `reason`. Tulis `inventory` di `spec.json` atau di file bagian.

## 5. Analisa sebelum menulis case
Bandingkan sumber yang tersedia dan catat tiap gap sebagai `analysis` (kategori, ref, sumber, temuan, dampak,
confidence, pertanyaan). Panduan: `references/coverage-checklist.md` bagian 1. Expected mengikuti FSD; konflik ke Analisa.

## 6. Rancang skenario
Checklist `references/coverage-checklist.md` bagian 2-9; aturan tulis `references/writing-rules.md`. Kelompokkan per
section `<Area> (<ref FSD>)` mengikuti alur pengguna. Skema dan kolom: `references/template-format.md`.

**Precondition per case** (`"precondition"`, daftar 2-3 butir, bukan lebih): role/akun, data awal, status, menu/posisi awal.
Contoh: `["Login sebagai Staff.", "Data awal: 3 produk aktif, 1 non-aktif.", "Posisi awal: halaman Produk."]`.
Ringkas tapi cukup agar orang lain bisa mengulang. Jangan mengulang langkah di sini.

## 7. Self-review
1. Tiap elemen inventaris punya case positif dan negatif atau alasan.
2. Expected tanpa kata terlarang atau dua kemungkinan benar.
3. Tiap case punya label sumber di awal Notes.
4. Tidak ada teks UI/pesan/angka spesifik berlabel `[Usulan]` ditulis seolah fakta.
5. Satu case satu verifikasi.
6. Tidak ada detail API di case apa pun.
7. Tiap case punya precondition 2-3 butir.
8. Distribusi prioritas dan rasio Negative dari `--check`, bukan perkiraan.
9. Butir FSD bermasalah ada di Analisa, bukan di case.

## 8. Tulis bertahap dan bangun
Tulis `spec_part1.json`, `spec_part2.json`, ... masing-masing `{"sections": [...], "analysis": [...], "inventory": [...]}`
(`analysis`, `inventory` opsional), lalu `spec.json` berisi `meta`, `precondition`, `inventory`, dan
`"parts": ["spec_part1.json", ...]` (relatif, tanpa `..`). Jalankan `build_scenario.py spec.json --check` persis seperti di prompt;
perbaiki semua ERROR dan tinjau peringatan `[Mutu]`. Server membangun Excel dan menjalankan pemeriksaan otomatis.

Tidak ada Bug List: bug dicatat tester di luar file ini.

## 9. Laporan akhir
Ringkas dan kritis: jumlah skenario per section/priority/platform, temuan analisa terpenting dengan confidence,
pertanyaan untuk SA/dev, status tiap sumber, asumsi, dan apa yang tidak dicakup. Jangan menyatakan "lengkap".
