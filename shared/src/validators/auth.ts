import { z } from "zod";

export const USERNAME_PATTERN = /^[a-z0-9._-]{3,64}$/;

export const loginSchema = z.object({
  username: z
    .string()
    .min(1, "Foydalanuvchi nomi kiritilmadi")
    .transform((v) => v.trim().toLowerCase())
    .refine((v) => USERNAME_PATTERN.test(v), "Foydalanuvchi nomi noto'g'ri"),
  password: z.string().min(1, "Parol kiritilmadi"),
  totp_code: z.string().optional(),
});

export type LoginInput = z.infer<typeof loginSchema>;
