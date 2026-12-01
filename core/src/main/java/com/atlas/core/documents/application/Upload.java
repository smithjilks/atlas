package com.atlas.core.documents.application;

import com.atlas.core.documents.domain.Document;

/**
 * The outcome of an upload.
 *
 * @param document the tenant's document for the file
 * @param created false when the tenant already had this file and nothing new was stored
 */
public record Upload(Document document, boolean created) {}
