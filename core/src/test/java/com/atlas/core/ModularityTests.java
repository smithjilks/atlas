package com.atlas.core;

import org.junit.jupiter.api.Test;
import org.springframework.modulith.core.ApplicationModules;
import org.springframework.modulith.docs.Documenter;

/**
 * Module boundaries (see docs/adr/0001-architecture.md). Each direct sub-package of
 * com.atlas.core is a module; other modules may use only its root package (its public API).
 */
class ModularityTests {

    private static final ApplicationModules MODULES = ApplicationModules.of(CoreApplication.class);

    @Test
    void modulesOnlyUseEachOthersPublicApi() {
        MODULES.verify();
    }

    @Test
    void writesModuleDocumentation() {
        // Writes C4 and module diagrams to target/spring-modulith-docs.
        new Documenter(MODULES).writeDocumentation();
    }
}
