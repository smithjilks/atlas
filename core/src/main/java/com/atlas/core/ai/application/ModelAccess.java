package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.AiProvider;

/**
 * What the AI service needs to call a workspace's model, key included, the workspace's web search
 * key if it has one, and its active answer instructions if any. Never sent to browsers.
 */
public record ModelAccess(
        AiProvider provider,
        String model,
        String baseUrl,
        String apiKey,
        String searchApiKey,
        ActiveInstructions instructions) {

    public ModelAccess(AiProvider provider, String model, String baseUrl, String apiKey, String searchApiKey) {
        this(provider, model, baseUrl, apiKey, searchApiKey, null);
    }

    public ModelAccess withInstructions(ActiveInstructions active) {
        return new ModelAccess(provider, model, baseUrl, apiKey, searchApiKey, active);
    }

    @Override
    public String toString() {
        return "ModelAccess[provider=" + provider + ", model=" + model + ", baseUrl=" + baseUrl
                + ", apiKey=***, searchApiKey=***, instructions="
                + (instructions == null ? "none" : "v" + instructions.version()) + "]";
    }
}
