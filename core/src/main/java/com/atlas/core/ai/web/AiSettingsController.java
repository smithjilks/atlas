package com.atlas.core.ai.web;

import com.atlas.core.ai.application.AiSettingsService;
import com.atlas.core.ai.domain.AiProvider;
import com.atlas.core.ai.domain.AiSettings;
import java.time.Instant;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** The workspace's model settings. The key goes in, but only its last characters ever come out. */
@RestController
@RequestMapping("/api/ai-settings")
class AiSettingsController {

    private final AiSettingsService settings;

    AiSettingsController(AiSettingsService settings) {
        this.settings = settings;
    }

    /** 204 when the workspace hasn't set up a model yet. */
    @GetMapping
    ResponseEntity<AiSettingsResponse> get() {
        return settings.current()
                .map(AiSettingsResponse::of)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }

    @PutMapping
    AiSettingsResponse configure(@RequestBody AiSettingsRequest request) {
        return AiSettingsResponse.of(
                settings.configure(request.provider(), request.model(), request.baseUrl(), request.apiKey()));
    }

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void clear() {
        settings.clear();
    }

    /** The workspace's own web search key, for the assistant; only its last characters come back. */
    @PutMapping("/search-key")
    AiSettingsResponse setSearchKey(@RequestBody SearchKeyRequest request) {
        return AiSettingsResponse.of(settings.setSearchKey(request.apiKey()));
    }

    @DeleteMapping("/search-key")
    ResponseEntity<AiSettingsResponse> clearSearchKey() {
        return settings.clearSearchKey()
                .map(AiSettingsResponse::of)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }

    /** A cheaper model on the same provider for simple questions; an empty name removes it. */
    @PutMapping("/fast-model")
    AiSettingsResponse setFastModel(@RequestBody FastModelRequest request) {
        return AiSettingsResponse.of(settings.setFastModel(request.model()));
    }

    /** Another provider, used only when the main one is down or rate limited. */
    @PutMapping("/fallback")
    AiSettingsResponse setFallback(@RequestBody AiSettingsRequest request) {
        return AiSettingsResponse.of(
                settings.setFallback(request.provider(), request.model(), request.baseUrl(), request.apiKey()));
    }

    @DeleteMapping("/fallback")
    AiSettingsResponse clearFallback() {
        return AiSettingsResponse.of(settings.clearFallback());
    }

    record FastModelRequest(String model) {}

    record SearchKeyRequest(String apiKey) {

        @Override
        public String toString() {
            return "SearchKeyRequest[apiKey=***]";
        }
    }

    record AiSettingsRequest(AiProvider provider, String model, String baseUrl, String apiKey) {

        @Override
        public String toString() {
            return "AiSettingsRequest[provider=" + provider + ", model=" + model + ", apiKey=***]";
        }
    }

    record AiSettingsResponse(
            AiProvider provider,
            String model,
            String baseUrl,
            boolean hasApiKey,
            String apiKeyHint,
            boolean hasSearchKey,
            String searchKeyHint,
            String fastModel,
            AiProvider fallbackProvider,
            String fallbackModel,
            String fallbackBaseUrl,
            boolean hasFallbackKey,
            String fallbackKeyHint,
            Instant updatedAt) {

        static AiSettingsResponse of(AiSettings settings) {
            return new AiSettingsResponse(
                    settings.provider(),
                    settings.model(),
                    settings.baseUrl(),
                    settings.apiKeyCiphertext() != null,
                    settings.apiKeyHint(),
                    settings.searchKeyCiphertext() != null,
                    settings.searchKeyHint(),
                    settings.fastModel(),
                    settings.fallbackProvider(),
                    settings.fallbackModel(),
                    settings.fallbackBaseUrl(),
                    settings.fallbackKeyCiphertext() != null,
                    settings.fallbackKeyHint(),
                    settings.updatedAt());
        }
    }
}
