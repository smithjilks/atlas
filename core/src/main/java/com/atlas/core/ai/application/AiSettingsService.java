package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.AiProvider;
import com.atlas.core.ai.domain.AiSettings;
import com.atlas.core.ai.domain.AiSettingsRepository;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.util.Optional;
import java.util.UUID;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Each workspace brings its own model provider and key; admins set them, everyone asks with them. */
@Service
public class AiSettingsService {

    private final AiSettingsRepository settings;
    private final SecretCipher cipher;
    private final Clock clock = Clock.systemUTC();

    AiSettingsService(AiSettingsRepository settings, SecretCipher cipher) {
        this.settings = settings;
        this.cipher = cipher;
    }

    /** The workspace's settings, if any; members see them too, so chat can say what answers. */
    @Transactional(readOnly = true)
    public Optional<AiSettings> current() {
        return settings.findForTenant(Sessions.requireTenant());
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AiSettings configure(AiProvider provider, String model, String baseUrl, String apiKey) {
        var tenantId = Sessions.requireTenant();
        var current = settings.findForTenant(tenantId).orElseGet(() -> AiSettings.forTenant(tenantId));
        current.configure(
                provider,
                model,
                baseUrl,
                apiKey,
                plaintext -> cipher.encrypt(tenantId, plaintext),
                Sessions.require().userId(),
                clock.instant());
        return settings.save(current);
    }

    /** Sets the web search key; the workspace chooses its model first. */
    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AiSettings setSearchKey(String searchKey) {
        var tenantId = Sessions.requireTenant();
        var current = settings.findForTenant(tenantId)
                .orElseThrow(() -> new IllegalArgumentException("Choose the workspace's AI model first"));
        current.setSearchKey(
                searchKey,
                plaintext -> cipher.encrypt(tenantId, plaintext),
                Sessions.require().userId(),
                clock.instant());
        return settings.save(current);
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public Optional<AiSettings> clearSearchKey() {
        return settings.findForTenant(Sessions.requireTenant()).map(current -> {
            current.clearSearchKey(Sessions.require().userId(), clock.instant());
            return settings.save(current);
        });
    }

    /** Sets the fast model for simple questions; a blank name removes it. */
    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AiSettings setFastModel(String fastModel) {
        var current = existing();
        current.setFastModel(fastModel, Sessions.require().userId(), clock.instant());
        return settings.save(current);
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AiSettings setFallback(AiProvider provider, String model, String baseUrl, String apiKey) {
        var tenantId = Sessions.requireTenant();
        var current = existing();
        current.setFallback(
                provider,
                model,
                baseUrl,
                apiKey,
                plaintext -> cipher.encrypt(tenantId, plaintext),
                Sessions.require().userId(),
                clock.instant());
        return settings.save(current);
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AiSettings clearFallback() {
        var current = existing();
        current.clearFallback(Sessions.require().userId(), clock.instant());
        return settings.save(current);
    }

    private AiSettings existing() {
        return settings.findForTenant(Sessions.requireTenant())
                .orElseThrow(() -> new IllegalArgumentException("Choose the workspace's AI model first"));
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public void clear() {
        settings.findForTenant(Sessions.requireTenant()).ifPresent(settings::delete);
    }

    /** The decrypted settings, for the AI service answering a member's question. */
    @PreAuthorize("hasAuthority('ASK')")
    @Transactional(readOnly = true)
    public Optional<ModelAccess> access() {
        return decrypted(Sessions.requireTenant());
    }

    /**
     * The decrypted settings, for background work in a system session for the tenant (the
     * ingestion worker extracting a document's entities). Refused in a member's session, which
     * goes through {@link #access()} and its permission check instead.
     */
    @Transactional(readOnly = true)
    public Optional<ModelAccess> accessForBackgroundWork() {
        if (!Session.SYSTEM_USER.equals(Sessions.require().userId())) {
            throw new AccessDeniedException("Background model access is for system sessions only");
        }
        return decrypted(Sessions.requireTenant());
    }

    private Optional<ModelAccess> decrypted(UUID tenantId) {
        return settings.findForTenant(tenantId)
                .map(s -> new ModelAccess(
                        s.provider(),
                        s.model(),
                        s.baseUrl(),
                        decrypt(tenantId, s.apiKeyCiphertext()),
                        decrypt(tenantId, s.searchKeyCiphertext()),
                        s.fastModel(),
                        s.fallbackProvider() == null
                                ? null
                                : new ModelAccess.Fallback(
                                        s.fallbackProvider(),
                                        s.fallbackModel(),
                                        s.fallbackBaseUrl(),
                                        decrypt(tenantId, s.fallbackKeyCiphertext())),
                        null));
    }

    private String decrypt(UUID tenantId, byte[] ciphertext) {
        return ciphertext == null ? null : cipher.decrypt(tenantId, ciphertext);
    }
}
