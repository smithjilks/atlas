package com.atlas.core.ai.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.net.URI;
import java.time.Instant;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Which provider and model answer a workspace's questions, and the workspace's own API key for it.
 * The key is held encrypted; only its last characters are kept readable, so people can tell which
 * key is in use without seeing it.
 */
@Entity
@Table(name = "ai_settings")
public class AiSettings {

    private static final int MAX_MODEL_LENGTH = 100;
    private static final int MAX_KEY_LENGTH = 500;
    private static final int HINT_LENGTH = 4;
    private static final Pattern MODEL = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._:/@-]*");

    @Id
    @Column(name = "tenant_id")
    private UUID tenantId;

    @Enumerated(EnumType.STRING)
    private AiProvider provider;

    private String model;

    @Column(name = "base_url")
    private String baseUrl;

    @Column(name = "api_key_ciphertext")
    private byte[] apiKeyCiphertext;

    @Column(name = "api_key_hint")
    private String apiKeyHint;

    @Column(name = "search_key_ciphertext")
    private byte[] searchKeyCiphertext;

    @Column(name = "search_key_hint")
    private String searchKeyHint;

    @Column(name = "updated_by")
    private UUID updatedBy;

    @Column(name = "updated_at")
    private Instant updatedAt;

    protected AiSettings() {}

    public static AiSettings forTenant(UUID tenantId) {
        var settings = new AiSettings();
        settings.tenantId = tenantId;
        return settings;
    }

    /**
     * Sets the provider and model. A new key replaces the stored one; without one, the stored key is
     * kept if it was for the same provider, so changing only the model needs no key.
     */
    public void configure(
            AiProvider provider,
            String model,
            String baseUrl,
            String apiKey,
            Encrypter encrypter,
            UUID by,
            Instant now) {
        if (provider == null) {
            throw new IllegalArgumentException("Choose a provider");
        }
        var keepsKey = provider == this.provider && apiKeyCiphertext != null;
        var newKey = apiKey == null || apiKey.isBlank() ? null : apiKey.strip();
        if (provider.needsApiKey() && newKey == null && !keepsKey) {
            throw new IllegalArgumentException("Enter an API key for " + displayName(provider));
        }
        if (newKey != null
                && (newKey.length() > MAX_KEY_LENGTH || newKey.chars().anyMatch(Character::isWhitespace))) {
            throw new IllegalArgumentException("That doesn't look like an API key");
        }
        this.model = validModel(model);
        this.baseUrl = provider.takesBaseUrl() ? validBaseUrl(baseUrl) : null;
        if (!provider.needsApiKey()) {
            this.apiKeyCiphertext = null;
            this.apiKeyHint = null;
        } else if (newKey != null) {
            this.apiKeyCiphertext = encrypter.encrypt(newKey);
            this.apiKeyHint = newKey.substring(Math.max(0, newKey.length() - HINT_LENGTH));
        }
        this.provider = provider;
        this.updatedBy = by;
        this.updatedAt = now;
    }

    /** Sets the workspace's web search key, for the assistant's web search tool. */
    public void setSearchKey(String searchKey, Encrypter encrypter, UUID by, Instant now) {
        var key = searchKey == null ? "" : searchKey.strip();
        if (key.isEmpty() || key.length() > MAX_KEY_LENGTH || key.chars().anyMatch(Character::isWhitespace)) {
            throw new IllegalArgumentException("That doesn't look like a search API key");
        }
        this.searchKeyCiphertext = encrypter.encrypt(key);
        this.searchKeyHint = key.substring(Math.max(0, key.length() - HINT_LENGTH));
        this.updatedBy = by;
        this.updatedAt = now;
    }

    /** Removes the web search key; the assistant then searches the web only with the server's. */
    public void clearSearchKey(UUID by, Instant now) {
        this.searchKeyCiphertext = null;
        this.searchKeyHint = null;
        this.updatedBy = by;
        this.updatedAt = now;
    }

    private static String validModel(String model) {
        var value = model == null ? "" : model.strip();
        if (value.isEmpty()
                || value.length() > MAX_MODEL_LENGTH
                || !MODEL.matcher(value).matches()) {
            throw new IllegalArgumentException("Enter the model's name, for example as the provider lists it");
        }
        return value;
    }

    private static String validBaseUrl(String baseUrl) {
        if (baseUrl == null || baseUrl.isBlank()) {
            throw new IllegalArgumentException("Enter the address your Ollama server is reached at");
        }
        try {
            var uri = URI.create(baseUrl.strip());
            var scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
            if (!(scheme.equals("http") || scheme.equals("https"))
                    || uri.getHost() == null
                    || uri.getUserInfo() != null
                    || uri.getQuery() != null
                    || uri.getFragment() != null) {
                throw new IllegalArgumentException();
            }
            var text = uri.toString();
            return text.endsWith("/") ? text.substring(0, text.length() - 1) : text;
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("Enter an http:// or https:// address, like http://localhost:11434");
        }
    }

    private static String displayName(AiProvider provider) {
        return switch (provider) {
            case ANTHROPIC -> "Anthropic";
            case OPENAI -> "OpenAI";
            case DEEPSEEK -> "DeepSeek";
            case OLLAMA -> "Ollama";
        };
    }

    public UUID tenantId() {
        return tenantId;
    }

    public AiProvider provider() {
        return provider;
    }

    public String model() {
        return model;
    }

    public String baseUrl() {
        return baseUrl;
    }

    public byte[] apiKeyCiphertext() {
        return apiKeyCiphertext;
    }

    public String apiKeyHint() {
        return apiKeyHint;
    }

    public byte[] searchKeyCiphertext() {
        return searchKeyCiphertext;
    }

    public String searchKeyHint() {
        return searchKeyHint;
    }

    public UUID updatedBy() {
        return updatedBy;
    }

    public Instant updatedAt() {
        return updatedAt;
    }

    /** Encrypts a key for this workspace. */
    @FunctionalInterface
    public interface Encrypter {
        byte[] encrypt(String plaintext);
    }
}
