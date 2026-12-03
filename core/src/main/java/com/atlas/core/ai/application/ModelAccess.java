package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.AiProvider;

/**
 * What the AI service needs to call a workspace's model, key included, and the workspace's web
 * search key if it has one. Never sent to browsers.
 */
public record ModelAccess(AiProvider provider, String model, String baseUrl, String apiKey, String searchApiKey) {

    @Override
    public String toString() {
        return "ModelAccess[provider=" + provider + ", model=" + model + ", baseUrl=" + baseUrl
                + ", apiKey=***, searchApiKey=***]";
    }
}
