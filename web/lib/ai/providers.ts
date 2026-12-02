import type { AiProvider } from "@/lib/api/types"

export type ProviderInfo = {
  id: AiProvider
  name: string
  /** One line on what choosing it means. */
  summary: string
  needsApiKey: boolean
  takesBaseUrl: boolean
  /** Shown in the model field's suggestions; any model the provider serves can be typed. */
  models: string[]
  keyPlaceholder?: string
  /** Where an admin creates a key. */
  keysUrl?: string
}

export const PROVIDERS: ProviderInfo[] = [
  {
    id: "ANTHROPIC",
    name: "Anthropic",
    summary: "Claude models, with your workspace's Anthropic API key.",
    needsApiKey: true,
    takesBaseUrl: false,
    models: ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
    keyPlaceholder: "sk-ant-…",
    keysUrl: "https://platform.claude.com/settings/keys",
  },
  {
    id: "OPENAI",
    name: "OpenAI",
    summary: "GPT models, with your workspace's OpenAI API key.",
    needsApiKey: true,
    takesBaseUrl: false,
    models: ["gpt-5", "gpt-5-mini"],
    keyPlaceholder: "sk-proj-…",
    keysUrl: "https://platform.openai.com/api-keys",
  },
  {
    id: "DEEPSEEK",
    name: "DeepSeek",
    summary: "DeepSeek models, with your workspace's DeepSeek API key.",
    needsApiKey: true,
    takesBaseUrl: false,
    models: ["deepseek-chat", "deepseek-reasoner"],
    keyPlaceholder: "sk-…",
    keysUrl: "https://platform.deepseek.com/api_keys",
  },
  {
    id: "OLLAMA",
    name: "Ollama",
    summary:
      "An open model on your own Ollama server. No key, nothing leaves it.",
    needsApiKey: false,
    takesBaseUrl: true,
    models: ["qwen3:8b", "llama3.2", "mistral"],
  },
]

export function providerInfo(id: AiProvider): ProviderInfo {
  return PROVIDERS.find((provider) => provider.id === id) ?? PROVIDERS[0]
}
