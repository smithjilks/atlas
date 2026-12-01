package com.atlas.core.documents.web;

import com.atlas.core.documents.application.UnreadableFileException;
import com.atlas.core.documents.application.UnsupportedFormatException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.multipart.support.MissingServletRequestPartException;

@RestControllerAdvice
class DocumentsExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(DocumentsExceptionHandler.class);

    @ExceptionHandler
    ProblemDetail unsupported(UnsupportedFormatException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.UNSUPPORTED_MEDIA_TYPE, e.getMessage());
        problem.setProperty("reason", "UNSUPPORTED_FORMAT");
        return problem;
    }

    @ExceptionHandler
    ProblemDetail missingFile(MissingServletRequestPartException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, "Choose a file to upload");
    }

    @ExceptionHandler
    ProblemDetail unreadable(UnreadableFileException e) {
        log.warn("Upload failed: {}", e.getMessage(), e);
        return ProblemDetail.forStatusAndDetail(
                HttpStatus.SERVICE_UNAVAILABLE, "The file couldn't be stored right now; try again");
    }
}
