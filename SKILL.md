---
name: qa-scenario
description: Membaca, mereview, mengecek, dan membuat test scenario QA dari dokumen pendukung (FSD/PRD, API Doc/Swagger, desain Figma) dalam format Excel perusahaan (sheet Statistic, Skenario, Analisa). Empat mode: Baca FSD, Review FSD, Cek Scenario, Generate Scenario. Gunakan setiap kali user meminta skenario/test case/test scenario, file "Scenario Sprint X Testing (Y)", ringkasan atau review FSD, pengecekan hasil scenario, review API contract atau Figma untuk kebutuhan testing, untuk project apa pun, meskipun user tidak menyebut kata "skill" atau "Excel".
---

# QA Scenario

Satu skill dengan empat mode. Prompt menyebut mode yang dipakai; baca file mode itu setelah
`references/shared-rules.md` (aturan bersama), lalu ikuti. Jangan membaca file mode lain.

| Mode | File | Keluaran |
|---|---|---|
| Baca FSD | `modes/read-fsd.md` | `report.md` (ringkasan FSD) |
| Review FSD | `modes/review-fsd.md` | `report.md` (temuan dan pertanyaan) |
| Cek Scenario | `modes/check-scenario.md` | `report.md` (validasi hasil Generate) |
| Generate Scenario | `modes/generate.md` | `spec.json` + `spec_part*.json` (dibangun jadi Excel oleh server) |

Project yang dibaca bisa berbeda-beda dan tidak saling berhubungan: jangan membawa asumsi domain, istilah,
tabel, atau URL dari project lain. Semua konteks datang dari dokumen yang diberikan.

Bahasa output: Bahasa Indonesia, kalimat pendek dan imperatif, menyebut tabel, kolom, dan teks UI yang
spesifik sesuai dokumen.

## File di skill ini

- `references/shared-rules.md` — aturan semua mode: sumber, label, `Perlu verifikasi`, input yang tersedia, keamanan.
- `references/sources-and-access.md` — cara membaca FSD, API Doc, Figma, repo.
- `references/writing-rules.md`, `references/coverage-checklist.md`, `references/template-format.md` — khusus Generate dan Cek Scenario.
- `modes/*.md` — instruksi tiap mode.
- `scripts/build_scenario.py` — spec JSON menjadi xlsx (+ sheet Analisa); `--check` untuk validasi.
- `scripts/check_scenario.py` — pemeriksaan otomatis spec (duplikat, inventaris, mutu).
- `assets/template.xlsx`, `assets/examples/example_spec.json` — template dan contoh spec.
