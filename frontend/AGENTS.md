# Frontend-specific instructions

- `frontend/` — Next.js 15 App Router, TypeScript strict, Tailwind CSS, Radix UI, Zustand va TanStack Query.
- Eng yaqin mavjud sahifa yoki komponentni etalon qil; yangi UI pattern yoki dependency qo'shma.
- Server state TanStack Queryda, kichik global client state Zustandda bo'lsin. API va WebSocket uchun `src/lib/`dagi mavjud klientlardan foydalan.
- O'zbek matnlar, uzun label va kirill/lotin aralash matnlar overflow qilmasligini saqla.
- Frontend o'zgargach `pnpm -C frontend type-check` ishlat. `npm run lint`/`next lint`ni ishlatma — bu repoda u ishonchli non-interactive tekshiruv emas.
- UI o'zgarishi 390×844 mobil va desktop holatida tekshiriladi; console hamda 4xx/5xx so'rovlar yo'q bo'lishi kerak.
- `bd` faqat issue asosidagi ishda ishlatiladi. Commit yoki push hech qachon avtomatik emas — foydalanuvchi so'rashi kerak.
