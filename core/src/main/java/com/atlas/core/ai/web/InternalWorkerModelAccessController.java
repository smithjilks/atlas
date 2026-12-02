package com.atlas.core.ai.web;

import com.atlas.core.ai.application.AiSettingsService;
import com.atlas.core.ai.application.ModelAccess;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import com.atlas.core.shared.WorkerTokenCheck;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/**
 * Hands the ingestion worker a workspace's model and decrypted key, so it can extract entities
 * from the workspace's documents with the workspace's own model. The worker acts for no member:
 * the worker token is the only credential, and the lookup runs as a system session for the
 * tenant, so row-level security still confines it to that tenant's settings.
 */
@RestController
class InternalWorkerModelAccessController {

    private final AiSettingsService settings;
    private final WorkerTokenCheck workerToken;

    InternalWorkerModelAccessController(AiSettingsService settings, WorkerTokenCheck workerToken) {
        this.settings = settings;
        this.workerToken = workerToken;
    }

    /** 404 when the workspace hasn't set up a model, 403 without the worker token. */
    @GetMapping("/internal/tenants/{tenantId}/model-access")
    ResponseEntity<ModelAccess> access(
            @PathVariable UUID tenantId,
            @RequestHeader(name = WorkerTokenCheck.HEADER, required = false) String token) {
        if (!workerToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        return Sessions.callAs(Session.system(tenantId), settings::accessForBackgroundWork)
                .map(access ->
                        ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(access))
                .orElseGet(() -> ResponseEntity.notFound().build());
    }
}
