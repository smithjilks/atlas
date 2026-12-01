package com.atlas.core.shared;

import java.util.Map;

/**
 * Sends templated email. Each template has an HTML and a plain-text version
 * (templates/mail/{name}.html and .txt), and both are sent so every client can show one.
 */
public interface Mailer {

    void send(Mail mail);

    /**
     * @param to recipient address
     * @param subject subject line
     * @param template template name without extension, e.g. "invitation"
     * @param model values the template reads; HTML templates escape them
     */
    record Mail(String to, String subject, String template, Map<String, Object> model) {}
}
