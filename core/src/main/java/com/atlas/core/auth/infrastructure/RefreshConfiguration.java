package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.application.RefreshSettings;
import com.atlas.core.auth.application.SignInSessions;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

/** Refresh token lifetimes from configuration, and the nightly purge of ended sign-in sessions. */
@Configuration(proxyBeanMethods = false)
@EnableScheduling
class RefreshConfiguration {

    private static final Logger log = LoggerFactory.getLogger(RefreshConfiguration.class);

    @Bean
    RefreshSettings refreshSettings(AuthProperties properties) {
        return new RefreshSettings(
                properties.refreshIdleTimeout(), properties.sessionMaxAge(), properties.refreshReuseGrace());
    }

    @Bean
    EndedSessionPurge endedSessionPurge(SignInSessions signIns) {
        return new EndedSessionPurge(signIns);
    }

    static class EndedSessionPurge {

        private final SignInSessions signIns;

        EndedSessionPurge(SignInSessions signIns) {
            this.signIns = signIns;
        }

        @Scheduled(cron = "${atlas.auth.purge-cron:0 30 3 * * *}")
        void purge() {
            var deleted = signIns.purgeEnded();
            if (deleted > 0) {
                log.info("Deleted {} ended sign-in sessions", deleted);
            }
        }
    }
}
