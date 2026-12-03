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

    /** A cheaper model on the same provider and key, for simple questions; null when none. */
    @Column(name = "fast_model")
    private String fastModel;

    @Enumerated(EnumType.STRING)
    @Column(name = "fallback_provider")
    private AiProvider fallbackProvider;

    @Column(name = "fallback_model")
    private String fallbackModel;

    @Column(name = "fallback_base_url")
    private String fallbackBaseUrl;

    @Column(name = "fallback_key_ciphertext")
    private byte[] fallbackKeyCiphertext;

    @Column(name = "fallback_key_hint")
    private String fallbackKeyHint;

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
        var newKey = newKey(provider, apiKey, keepsKey);
        this.model = validModel(model);
        if (provider != this.provider || this.model.equals(fastModel)) {
            // The fast model belongs to the provider; a new provider needs one of its own.
            this.fastModel = null;
        }
        this.baseUrl = provider.takesBaseUrl() ? validBaseUrl(baseUrl) : null;
        if (!provider.needsApiKey()) {
            this.apiKeyCiphertext = null;
            this.apiKeyHint = null;
        } else if (newKey != null) {
            this.apiKeyCiphertext = encrypter.encrypt(newKey);
            this.apiKeyHint = hint(newKey);
        }
        this.provider = provider;
        this.updatedBy = by;
        this.updatedAt = now;
    }

    /** Sets (or, with a blank name, removes) the fast model, used for simple questions. */
    public void setFastModel(String fastModel, UUID by, Instant now) {
        if (fastModel == null || fastModel.isBlank()) {
            this.fastModel = null;
        } else {
            var name = validModel(fastModel);
            if (name.equals(model)) {
                throw new IllegalArgumentException("Choose a different model from the main one");
            }
            this.fastModel = name;
        }
        this.updatedBy = by;
        this.updatedAt = now;
    }

    /**
     * Sets the fallback provider, used only when the main one is down or rate limited. Like the
     * main settings, a stored key is kept when the provider stays the same and no new key is given.
     */
    public void setFallback(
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
        var name = validModel(model);
        if (provider == this.provider && name.equals(this.model)) {
            throw new IllegalArgumentException("Choose a different provider or model from the main one");
        }
        var keepsKey = provider == fallbackProvider && fallbackKeyCiphertext != null;
        var newKey = newKey(provider, apiKey, keepsKey);
        this.fallbackModel = name;
        this.fallbackBaseUrl = provider.takesBaseUrl() ? validBaseUrl(baseUrl) : null;
        if (!provider.needsApiKey()) {
            this.fallbackKeyCiphertext = null;
            this.fallbackKeyHint = null;
        } else if (newKey != null) {
            this.fallbackKeyCiphertext = encrypter.encrypt(newKey);
            this.fallbackKeyHint = hint(newKey);
        }
        this.fallbackProvider = provider;
        this.updatedBy = by;
        this.updatedAt = now;
    }

    public void clearFallback(UUID by, Instant now) {
        this.fallbackProvider = null;
        this.fallbackModel = null;
        this.fallbackBaseUrl = null;
        this.fallbackKeyCiphertext = null;
        this.fallbackKeyHint = null;
        this.updatedBy = by;
        this.updatedAt = now;
    }

    private static String newKey(AiProvider provider, String apiKey, boolean keepsKey) {
        var key = apiKey == null || apiKey.isBlank() ? null : apiKey.strip();
        if (provider.needsApiKey() && key == null && !keepsKey) {
            throw new IllegalArgumentException("Enter an API key for " + displayName(provider));
        }
        if (key != null && (key.length() > MAX_KEY_LENGTH || key.chars().anyMatch(Character::isWhitespace))) {
            throw new IllegalArgumentException("That doesn't look like an API key");
        }
        return key;
    }

    private static String hint(String key) {
        return key.substring(Math.max(0, key.length() - HINT_LENGTH));
    }

    /** Sets the workspace's web search key, for the assistant's web search tool. */
    public void setSearchKey(String searchKey, Encrypter encrypter, UUID by, Instant now) {
        var key = searchKey == null ? "" : searchKey.strip();
        if (key.isEmpty() || key.length() > MAX_KEY_LENGTH || key.chars().anyMatch(Character::isWhitespace)) {
            throw new IllegalArgumentException("That doesn't look like a search API key");
        }
        this.searchKeyCiphertext = encrypter.encrypt(key);
        this.searchKeyHint = hint(key);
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

    public String fastModel() {
        return fastModel;
    }

    public AiProvider fallbackProvider() {
        return fallbackProvider;
    }

    public String fallbackModel() {
        return fallbackModel;
    }

    public String fallbackBaseUrl() {
        return fallbackBaseUrl;
    }

    public byte[] fallbackKeyCiphertext() {
        return fallbackKeyCiphertext;
    }

    public String fallbackKeyHint() {
        return fallbackKeyHint;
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
