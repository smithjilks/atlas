package com.atlas.core.documents.application;

/** The upload couldn't be read or stored, through no fault of its content. */
public class UnreadableFileException extends RuntimeException {

    public UnreadableFileException(String message, Throwable cause) {
        super(message, cause);
    }
}
