# Mode Review FSD

Tujuan: temukan celah FSD sebelum testing, agar PO/BA bisa memperbaikinya. Terapkan `references/shared-rules.md`.
Baca semua `fsd_*.md` dengan Read (paralel). Bila ada API Doc/Figma/repo, baca juga.

## Yang dicari
- **Ambigu**: kalimat yang bisa dibaca dua cara, istilah tak terdefinisi, kata tak terukur ("cepat", "wajar").
- **Kontradiksi**: angka/operator/istilah/alur berbeda antar bagian; salah salin dari bagian lain; Out of Scope yang bertentangan.
- **Kurang**: validasi, batas, nilai default, pesan, role, status akhir, kondisi gagal, data legacy, akses tanpa izin yang tidak didefinisikan.
- **Nilai hilang**: ambang, batas waktu, toleransi, ukuran maksimum, format.
- **Butir tak bermakna**: kosong atau sisa ketikan.
- **Ketidaksesuaian antarsumber** (hanya bila Figma/API Doc diberikan): FSD vs Figma (label, urutan, empty state, elemen yang hanya ada di satu sumber),
  FSD vs API Doc (nama field, tipe, wajib/tidak, format, batas), Figma vs API Doc. Tanpa sumber itu, jangan membuat temuan tentang ketiadaannya.
- **Risiko bisnis**: efek samping lintas fitur, data yang bisa rusak.

## Isi laporan (`report.md`, Markdown)

1. **Ringkasan** — jumlah temuan per tingkat risiko, tiga temuan terpenting, status sumber.
2. **Temuan** — diurutkan **Tinggi, Sedang, Rendah**. Tiap temuan: nomor, kategori, rujukan `[FSD x.y]` (+ `[Figma: ...]`/`[API Doc]` bila lintas sumber),
   kutipan singkat bagian bermasalah, dampak ke pengujian, keyakinan (High/Medium/Low), dan **pertanyaan untuk PO/BA** yang bisa dijawab ya/tidak atau dengan satu nilai.
   Risiko Tinggi: bisa menyebabkan data salah, celah akses, atau case tak bisa ditentukan Expected-nya.
3. **Daftar pertanyaan** — gabungan semua pertanyaan, dikelompokkan per penerima (PO, BA, Dev).
4. **Tidak dicakup** — apa yang tidak direview (sumber gagal, bagian terlewat).

Jangan menulis test case. Jangan menebak jawaban. Jangan menyatakan FSD "lengkap".
