package com.atlas.core.ai.domain;

/** The model providers a workspace can choose to answer its questions. */
public enum AiProvider {
    ANTHROPIC(true, false),
    OPENAI(true, false),
    DEEPSEEK(true, false),
    /** A model the workspace runs itself; no key, reached at the workspace's base URL. */
    OLLAMA(false, true);

    private final boolean needsApiKey;
    private final boolean takesBaseUrl;

    AiProvider(boolean needsApiKey, boolean takesBaseUrl) {
        this.needsApiKey = needsApiKey;
        this.takesBaseUrl = takesBaseUrl;
    }

    public boolean needsApiKey() {
        return needsApiKey;
    }

    public boolean takesBaseUrl() {
        return takesBaseUrl;
    }
}
