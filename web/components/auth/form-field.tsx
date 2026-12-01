import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"

/** A labelled input with its description and errors wired up for screen readers. */
export function FormField({
  name,
  label,
  description,
  errors,
  ...input
}: {
  name: string
  label: string
  description?: string
  errors?: string[]
} & Omit<React.ComponentProps<typeof Input>, "name">) {
  const id = `field-${name}`
  const invalid = Boolean(errors?.length)
  return (
    <Field data-invalid={invalid || undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        name={name}
        aria-invalid={invalid || undefined}
        aria-describedby={
          invalid
            ? `${id}-error`
            : description
              ? `${id}-description`
              : undefined
        }
        {...input}
      />
      {description && !invalid && (
        <FieldDescription id={`${id}-description`}>
          {description}
        </FieldDescription>
      )}
      {invalid && (
        <FieldError
          id={`${id}-error`}
          errors={errors!.map((message) => ({ message }))}
        />
      )}
    </Field>
  )
}
