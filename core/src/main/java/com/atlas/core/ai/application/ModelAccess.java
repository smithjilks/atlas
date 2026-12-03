package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.AiProvider;

/**
 * What the AI service needs to call a workspace's model, key included: the main model, the fast
 * model for simple questions and the fallback provider if the workspace set them, its web search
 * key, and its active answer instructions. Never sent to browsers.
 */
public record ModelAccess(
        AiProvider provider,
        String model,
        String baseUrl,
        String apiKey,
        String searchApiKey,
        String fastModel,
        Fallback fallback,
        ActiveInstructions instructions) {

    public ModelAccess(AiProvider provider, String model, String baseUrl, String apiKey, String searchApiKey) {
        this(provider, model, baseUrl, apiKey, searchApiKey, null, null, null);
    }

    public ModelAccess withInstructions(ActiveInstructions active) {
        return new ModelAccess(provider, model, baseUrl, apiKey, searchApiKey, fastModel, fallback, active);
    }

    @Override
    public String toString() {
        return "ModelAccess[provider=" + provider + ", model=" + model + ", baseUrl=" + baseUrl
                + ", apiKey=***, searchApiKey=***, fastModel=" + fastModel + ", fallback=" + fallback
                + ", instructions=" + (instructions == null ? "none" : "v" + instructions.version()) + "]";
    }

    /** The provider used when the main one is down or rate limited. */
    public record Fallback(AiProvider provider, String model, String baseUrl, String apiKey) {

        @Override
        public String toString() {
            return "Fallback[provider=" + provider + ", model=" + model + ", apiKey=***]";
        }
    }
}
