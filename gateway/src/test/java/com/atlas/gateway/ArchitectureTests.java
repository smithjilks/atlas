package com.atlas.gateway;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;

/**
 * Architecture rules for the gateway (see docs/adr/0001-architecture.md). The gateway is a thin
 * reactive edge: no persistence, no blocking servlet stack, and no cycles between its packages.
 */
@AnalyzeClasses(packages = "com.atlas.gateway", importOptions = ImportOption.DoNotIncludeTests.class)
class ArchitectureTests {

    @ArchTest
    static final ArchRule noPersistence = noClasses()
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage("jakarta.persistence..", "org.springframework.data.jpa..", "java.sql..", "javax.sql..")
            .because("the gateway holds no business data; that belongs in core");

    @ArchTest
    static final ArchRule noServletStack = noClasses()
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage("jakarta.servlet..", "org.springframework.web.servlet..")
            .because("the gateway is reactive (WebFlux); blocking servlet APIs would tie up event-loop threads");

    @ArchTest
    static final ArchRule noPackageCycles = slices().matching("com.atlas.gateway.(*)..")
            .should()
            .beFreeOfCycles()
            .allowEmptyShould(true);
}
