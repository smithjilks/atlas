package com.atlas.core.documents.application;

/** The file isn't in a format Atlas can read. */
public class UnsupportedFormatException extends RuntimeException {

    public UnsupportedFormatException(String message) {
        super(message);
    }
}
