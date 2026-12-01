package com.atlas.core;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RestController;

/**
 * Layer rules inside each module. Dependencies point inward:
 * web and infrastructure -> application -> domain. Spring Modulith (ModularityTests) checks the
 * boundaries between modules; these rules check the layers within them.
 *
 * <p>Rules allow empty matches because modules are added over time and thin modules may skip
 * layers.
 */
@AnalyzeClasses(packages = "com.atlas.core", importOptions = ImportOption.DoNotIncludeTests.class)
class ArchitectureTests {

    // Scoped to Atlas's packages: a bare "..web.." would also match org.springframework.web.
    private static final String DOMAIN = "com.atlas.core..domain..";
    private static final String APPLICATION = "com.atlas.core..application..";
    private static final String INFRASTRUCTURE = "com.atlas.core..infrastructure..";
    private static final String WEB = "com.atlas.core..web..";

    @ArchTest
    static final ArchRule domainDependsOnNothingOutward = noClasses()
            .that()
            .resideInAPackage(DOMAIN)
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage(APPLICATION, INFRASTRUCTURE, WEB)
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule domainIsFrameworkFree = noClasses()
            .that()
            .resideInAPackage(DOMAIN)
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage("org.springframework..", "org.apache.kafka..", "software.amazon..")
            .because("the domain may use JPA annotations but no other framework code")
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule applicationDoesNotDependOnAdapters = noClasses()
            .that()
            .resideInAPackage(APPLICATION)
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage(INFRASTRUCTURE, WEB)
            .because("use cases depend on ports; adapters implement them")
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule applicationIsTransportFree = noClasses()
            .that()
            .resideInAPackage(APPLICATION)
            .should()
            .dependOnClassesThat()
            .resideInAnyPackage("org.springframework.web..", "org.springframework.http..", "jakarta.servlet..")
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule infrastructureDoesNotUseWeb = noClasses()
            .that()
            .resideInAPackage(INFRASTRUCTURE)
            .should()
            .dependOnClassesThat()
            .resideInAPackage(WEB)
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule webDoesNotUseInfrastructure = noClasses()
            .that()
            .resideInAPackage(WEB)
            .should()
            .dependOnClassesThat()
            .resideInAPackage(INFRASTRUCTURE)
            .because("controllers call use cases, never adapters directly")
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule controllersLiveInWeb = classes()
            .that()
            .areAnnotatedWith(RestController.class)
            .or()
            .areAnnotatedWith(Controller.class)
            .should()
            .resideInAPackage(WEB)
            .allowEmptyShould(true);

    @ArchTest
    static final ArchRule nothingOutsideWebUsesWeb = noClasses()
            .that()
            .resideOutsideOfPackage(WEB)
            .should()
            .dependOnClassesThat()
            .resideInAPackage(WEB)
            .allowEmptyShould(true);
}
