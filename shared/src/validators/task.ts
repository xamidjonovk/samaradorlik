import { z } from "zod";

export const URGENT_MAX_HOURS = 24;

export const createTaskSchema = z
  .object({
    title: z.string().min(3, "Sarlavha kamida 3 belgi"),
    description: z.string().optional(),
    type: z.enum(["simple", "linked", "recurring", "urgent", "team"]),
    priority: z.enum(["high", "medium", "low"]),
    assignee_ids: z.array(z.string().uuid()).min(1, "Kamida bitta ijrochi"),
    supervisor_ids: z.array(z.string().uuid()).default([]),
    department_id: z.string().uuid().optional().or(z.literal("")),
    source_id: z.string().uuid().optional().or(z.literal("")),
    deadline: z.string().optional(),
    tags_csv: z.string().optional(),
  })
  .superRefine((val, ctx) => {
    if (val.type === "urgent" && val.deadline) {
      const dl = new Date(val.deadline).getTime();
      const now = Date.now();
      if (Number.isNaN(dl) || dl <= now) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["deadline"],
          message: "Tezkor deadline kelajakda bo'lishi shart",
        });
      } else if (dl - now > URGENT_MAX_HOURS * 60 * 60 * 1000) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["deadline"],
          message: `Tezkor deadline ≤ ${URGENT_MAX_HOURS} soat`,
        });
      }
    }
  });

export type CreateTaskInput = z.infer<typeof createTaskSchema>;
