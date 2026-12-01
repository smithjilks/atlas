package com.atlas.core.shared.infrastructure;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableAsync;

/**
 * Runs application module listeners (e.g. sending email) off the request thread. With virtual
 * threads enabled, Boot's executor gives each task its own virtual thread.
 */
@Configuration(proxyBeanMethods = false)
@EnableAsync
class AsyncConfiguration {}
