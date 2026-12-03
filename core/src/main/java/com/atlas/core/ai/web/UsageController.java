package com.atlas.core.ai.web;

import com.atlas.core.ai.application.ModelUsageService;
import com.atlas.core.ai.application.ModelUsageService.Summary;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Admins see what their workspace's answers cost, per day and per model. */
@RestController
class UsageController {

    private final ModelUsageService usage;

    UsageController(ModelUsageService usage) {
        this.usage = usage;
    }

    @GetMapping("/api/usage")
    Summary summary(@RequestParam(defaultValue = "30") int days) {
        return usage.summary(days);
    }
}
