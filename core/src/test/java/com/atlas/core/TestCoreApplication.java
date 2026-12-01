package com.atlas.core;

import org.springframework.boot.SpringApplication;

/** Runs core locally against a throwaway Postgres container. */
public class TestCoreApplication {

    public static void main(String[] args) {
        SpringApplication.from(CoreApplication::main)
                .with(TestcontainersConfiguration.class)
                .run(args);
    }
}
