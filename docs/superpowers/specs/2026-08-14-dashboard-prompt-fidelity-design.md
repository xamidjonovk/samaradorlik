# Dashboard prompt fidelity design

## Maqsad

Foydalanuvchi Excel fayldagi mavjud varaq, ustun yoki qatorlarni oddiy
matnli promptda aytsa, dashboard aynan shu ma'lumotlardan tuzilishi kerak.
Masalan, `Chirchiq va Bekobod qatorlari, reja va amal ustunlari bilan mini
jadval` so'rovi boshqa hudud yoki yaqin ma'noli ustun bilan almashtirilmaydi.

## Muammo

Hozir modelga fayl tuzilmasi va namunaviy satrlar beriladi. `validate_spec`
esa Excelga mos keladigan, ammo promptda aytilmagan qator yoki ustunni ham
qabul qiladi. Natijada texnik jihatdan to'g'ri, lekin foydalanuvchi so'ragan
narsadan boshqa dashboard chiqishi mumkin.

## Yechim

1. **Promptdagi dalillarni avtomatik topish.** Backend foydalanuvchi va admin
   promptidan Excelda haqiqatan bor varaq nomlari, ustun nomlari va nomlar
   ustunidagi qator qiymatlarini topadi. Foydalanuvchi qo'shimcha maxsus
   sintaksis yozmaydi.
2. **Modelga aniq majburiy kontekst berish.** Topilgan nomlar va ularning
   Excel manbasi alohida `PROMPTDAGI MAJBURIY MA'LUMOTLAR` qismida uzatiladi.
   Model faqat shu dalillardan tegishli banner, jadval yoki diagramma blokini
   tuzishi kerak.
3. **Aniq qatorlarni tanlash uchun yangi `include_rows` maydoni.** Mini jadval
   specida Excel nomlari bo'yicha tanlanadigan qatorlar ro'yxati bo'ladi.
   Bu bir nechta qatorni `filters`ning AND cheklovisiz aynan ko'rsatadi va
   qiymatlarni faqat Excel kataklaridan hisoblaydi.
4. **Promptga moslik tekshiruvi va bir marta tuzatib so'rash.** Model javobi
   Excelga tekshirilgandan keyin majburiy varaq, ustun yoki qator yo'qligi
   tekshiriladi. Mos kelmasa, modelga aynan qaysi dalil tushib qolganini aytib
   ikkinchi urinish yuboriladi. Yaqin ma'noli almashtirish qabul qilinmaydi.
5. **Ishonchli yakun.** Ikkinchi urinish ham bajarilmasa, backend topilgan
   dalillardan deterministik mini jadval/banner quradi. Topilmagan atama uchun
   esa Excelda topilmagani aniq aytiladi; tizim taxmin qilib boshqa ma'lumotni
   chiqarmaydi.

## Qamrov va moslik

- Mavjud erkin prompt oqimi va tahrirlovchi saqlanadi.
- `include_rows` backend sxemasi, umumiy TypeScript tiplari va tahrirlovchida
  ko'rinadi; eski saqlangan dashboardlar o'zgarishsiz ishlaydi.
- Tanlangan qatorlar keyingi umumiy filter, tartiblash va limitdan oldin
  qo'llanadi, shuning uchun foydalanuvchi aytgan qatorlar yo'qolmaydi.
- Promptda aniq Excel nomi aytilmagan bo'lsa, hozirgi aqlli avtomatik tanlash
  xatti-harakati saqlanadi.

## Xatolik holatlari

- Promptdagi aniq nom Excelda bo'lmasa, bu nom ko'rsatilgan tushunarli xabar
  qaytadi; boshqa qator yoki ustun bilan to'ldirilmaydi.
- Bir nom bir necha joyda uchrasa, qator qaysi varaq va qaysi nomlar ustunidan
  olingani modelga beriladi; tekshiruv ham shu manbaga bog'lanadi.
- Model qo'lda son yoki Excelda bo'lmagan qator yuborsa, mavjud `trusted=False`
  himoyasi buni tashlab yuboradi va prompt-moslik tekshiruvi qayta urinishni
  ishga tushiradi.

## Tekshiruvlar

- Bir nechta aniq qatorli mini jadval aynan shu qatorlarni va Excel qiymatlarini
  chiqaradi.
- Aniq ustun va varaq so'rovi noto'g'ri, ammo Excelga mos AI javobini rad etadi.
- Birinchi javobda dalil yo'qolsa, tuzatish feedbacki bilan ikkinchi urinish
  ishlaydi.
- Excelda bo'lmagan nom hech qachon o'xshash ma'lumot bilan almashtirilmaydi.
- Aniq nomlarsiz eski promptlar avvalgi avtomatik tanlash oqimini saqlaydi.
