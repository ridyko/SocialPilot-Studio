# SocialPilot Studio — Chrome Extension (Manifest V3)

Ekstensi pendamping resmi untuk akses cepat ke dashboard, melihat Upload Queue & Scheduled Posts, serta mengunggah video ke Media Library backend SocialPilot Studio.

> **Catatan**: Ekstensi ini **bukan** pengganti backend scheduler dan **tidak** melakukan otomatisasi browser pada situs media sosial.

## Cara Memasang di Google Chrome (Developer Mode)
1. Buka `chrome://extensions/`.
2. Aktifkan **Developer mode** di pojok kanan atas.
3. Klik **Load unpacked**, lalu pilih folder `browser-extension/`.
4. Buka dashboard SocialPilot Studio → menu **Settings** → klik **Buat / Reset Token Ekstensi**.
5. Klik ikon ekstensi SocialPilot Studio, masukkan URL backend (`http://localhost:8000`) dan Bearer Token tersebut, lalu klik **Simpan & Sinkronkan**.
