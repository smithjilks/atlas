import type { AiProvider } from "@/lib/api/types"
import { cn } from "@/lib/utils"

import {
  AnthropicIcon,
  DeepSeekIcon,
  OllamaIcon,
  OpenAIIcon,
} from "./provider-icons"

const ICONS = {
  ANTHROPIC: AnthropicIcon,
  OPENAI: OpenAIIcon,
  DEEPSEEK: DeepSeekIcon,
  OLLAMA: OllamaIcon,
} satisfies Record<AiProvider, unknown>

/** A provider's logo; decorative, so pair it with the provider's name. */
export function ProviderLogo({
  provider,
  className,
}: {
  provider: AiProvider
  className?: string
}) {
  const Icon = ICONS[provider]
  return <Icon className={cn("size-5 shrink-0", className)} />
}
