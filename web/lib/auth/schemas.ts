import { z } from "zod"

/** The same rules core applies, checked first here so mistakes show up next to the field. */
const email = z.email({ error: "Enter a valid email address" }).trim().max(254)

const password = z
  .string()
  .refine((value) => [...value].length >= 8, {
    error: "Use at least 8 characters",
  })
  .refine((value) => new TextEncoder().encode(value).length <= 72, {
    error: "That password is too long",
  })

export const signInSchema = z.object({
  email,
  password: z.string().min(1, { error: "Enter your password" }),
})

export const signUpSchema = z.object({
  displayName: z
    .string()
    .trim()
    .min(1, { error: "Enter your name" })
    .max(100, { error: "Use at most 100 characters" }),
  email,
  password,
})
