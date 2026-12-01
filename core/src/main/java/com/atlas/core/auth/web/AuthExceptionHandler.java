package com.atlas.core.auth.web;

import com.atlas.core.auth.application.InvalidCredentialsException;
import com.atlas.core.auth.application.InvalidRefreshTokenException;
import com.atlas.core.auth.application.NotAMemberException;
import com.atlas.core.identity.EmailAlreadyRegisteredException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/** RFC 9457 problem responses for sign-up, sign-in and tenant switching. */
@RestControllerAdvice
class AuthExceptionHandler {

    @ExceptionHandler
    ProblemDetail invalidCredentials(InvalidCredentialsException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.UNAUTHORIZED, e.getMessage());
    }

    /** The client should drop its tokens and send the user to sign in. */
    @ExceptionHandler
    ProblemDetail invalidRefreshToken(InvalidRefreshTokenException e) {
        var problem = ProblemDetail.forStatusAndDetail(HttpStatus.UNAUTHORIZED, e.getMessage());
        problem.setProperty("reason", "SIGN_IN_AGAIN");
        return problem;
    }

    @ExceptionHandler
    ProblemDetail emailTaken(EmailAlreadyRegisteredException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage());
    }

    @ExceptionHandler
    ProblemDetail notAMember(NotAMemberException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.FORBIDDEN, e.getMessage());
    }
}
