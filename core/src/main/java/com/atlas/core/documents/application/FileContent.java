package com.atlas.core.documents.application;

import java.io.IOException;
import java.io.InputStream;

/** The bytes of an uploaded file. Each call opens a fresh stream from the start. */
@FunctionalInterface
public interface FileContent {

    InputStream open() throws IOException;
}
