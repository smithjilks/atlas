package com.atlas.core.documents.application;

/** A file as it arrived with an upload request. */
public record UploadedFile(String filename, long sizeBytes, FileContent content) {}
