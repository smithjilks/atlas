package com.atlas.core.ai.application;

public class InstructionsNotFoundException extends RuntimeException {

    public InstructionsNotFoundException() {
        super("No such version of the answer instructions");
    }
}
