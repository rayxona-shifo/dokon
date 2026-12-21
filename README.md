# Telegram savdo boti + Mini App

Mijoz botda **🛒 Do'konni ochish** tugmasini bosadi → mini app ochiladi → mahsulot tanlaydi,
savatga qo'shadi, ism/telefon/manzilni yozadi → **Buyurtma berish**. Bot buyurtmani mijozga
tasdiqlaydi va sizga (adminga) yuboradi. Barcha buyurtmalar `orders.jsonl` faylida saqlanadi.

## Tuzilishi

```
bot.py              — bot (aiogram 3)
webapp/index.html   — mini app (katalog, qidiruv, savat, buyurtma formasi)
webapp/products.json— mahsulotlar ro'yxati (nomi, narxi, kategoriya, emoji)
.env.example        — sozlamalar namunasi
```

## Ishga tushirish

1. **Bot yarating:** Telegram'da @BotFather → `/newbot` → tokenni oling.
2. **Mini appni HTTPS'ga joylang** (Telegram faqat HTTPS qabul qiladi). Eng oson yo'l —
   GitHub Pages: yangi repo oching, `webapp` ichidagi 2 ta faylni yuklang,
   Settings → Pages → Branch: `main` → Save. Manzil: `https://<login>.github.io/<repo>/`.
   (Netlify, Vercel yoki Cloudflare Pages ham bo'ladi — papkani sudrab tashlash kifoya.)
3. **Sozlamalar:** `.env.example` dan nusxa olib `.env` deb nomlang va to'ldiring.
4. **O'rnating va ishga tushiring:**
   ```powershell
   pip install -r requirements.txt
   ```
   ```powershell
   python bot.py
   ```
5. Botga `/id` yozing → chiqqan raqamni `.env` dagi `ADMIN_ID` ga qo'ying → botni qayta ishga tushiring.
6. `/start` → **🛒 Do'konni ochish**.

## Buyruqlar

- `/start` — do'kon tugmasini chiqaradi
- `/id` — Telegram ID'ingizni ko'rsatadi
- `/orders` — oxirgi 10 ta buyurtma (faqat admin uchun)

## Mahsulotlarni o'zgartirish

`webapp/products.json` ni tahrirlang. Har bir mahsulotda: `name`, `category`, `image` (masalan
`img/jigar.jpg`, bo'sh bo'lsa `emoji` ko'rsatiladi), `variants` (hajm va narx, masalan Kichik/Katta idish),
`composition` (tarkibi), `features` (xususiyatlari), `usage` (iste'mol tartibi), `warning` (ixtiyoriy ogohlantirish).
Rasmlarni `webapp/img/` papkasiga qo'ying. **Muhim:** shu faylni ham hostingda, ham bot yonida
yangilang — bot narxlarni o'z nusxasidan hisoblaydi (mijoz narxni soxtalashtira olmasligi uchun).

## Bilish kerak

- Buyurtma `Telegram.WebApp.sendData` orqali yuboriladi — bu faqat **pastdagi klaviatura tugmasi**
  orqali ochilgan mini appda ishlaydi (menyu tugmasi yoki inline tugmada emas).
- Mini appni oddiy brauzerda ochsangiz ham ishlaydi (test rejimi): buyurtma o'rniga yuboriladigan
  ma'lumot ko'rsatiladi.
- Bot doim ishlab turishi uchun uni server/VPS'da (yoki Railway, Render kabi xizmatda) ishga tushiring.
