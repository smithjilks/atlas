package com.atlas.core.tenancy.web;

import com.atlas.core.tenancy.InvitationException;
import com.atlas.core.tenancy.application.NoSuchMemberException;
import com.atlas.core.tenancy.domain.AdminPolicy;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class TenancyExceptionHandler {

    @ExceptionHandler
    ProblemDetail invitation(InvitationException e) {
        var status = switch (e.reason()) {
            case NOT_FOUND -> HttpStatus.NOT_FOUND;
            case EXPIRED -> HttpStatus.GONE;
            case ALREADY_ACCEPTED, ALREADY_INVITED -> HttpStatus.CONFLICT;
            case WRONG_ACCOUNT -> HttpStatus.FORBIDDEN;
        };
        var problem = ProblemDetail.forStatusAndDetail(status, e.getMessage());
        problem.setProperty("reason", e.reason().name());
        return problem;
    }

    @ExceptionHandler
    ProblemDetail lastAdmin(AdminPolicy.LastAdminException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage());
        problem.setProperty("reason", "LAST_ADMIN");
        return problem;
    }

    @ExceptionHandler
    ProblemDetail noSuchMember(NoSuchMemberException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
    }
}
