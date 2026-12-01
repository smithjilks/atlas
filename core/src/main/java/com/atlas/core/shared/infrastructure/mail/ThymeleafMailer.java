package com.atlas.core.shared.infrastructure.mail;

import com.atlas.core.shared.Mailer;
import jakarta.mail.MessagingException;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.mail.MailSendException;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.MimeMessageHelper;
import org.springframework.stereotype.Component;
import org.thymeleaf.TemplateEngine;
import org.thymeleaf.context.Context;
import org.thymeleaf.templatemode.TemplateMode;
import org.thymeleaf.templateresolver.ClassLoaderTemplateResolver;

/** Renders mail templates with Thymeleaf and sends them over SMTP as multipart (text + HTML). */
@Component
class ThymeleafMailer implements Mailer {

    private final JavaMailSender sender;
    private final String from;
    private final TemplateEngine templates = new TemplateEngine();

    ThymeleafMailer(JavaMailSender sender, @Value("${atlas.mail.from}") String from) {
        this.sender = sender;
        this.from = from;
        templates.addTemplateResolver(resolver(TemplateMode.HTML, ".html", 1));
        templates.addTemplateResolver(resolver(TemplateMode.TEXT, ".txt", 2));
    }

    @Override
    public void send(Mail mail) {
        var context = new Context();
        context.setVariables(mail.model());
        var text = templates.process(mail.template() + ".txt", context);
        var html = templates.process(mail.template() + ".html", context);
        try {
            var message = sender.createMimeMessage();
            var helper = new MimeMessageHelper(message, true, StandardCharsets.UTF_8.name());
            helper.setFrom(from);
            helper.setTo(mail.to());
            helper.setSubject(mail.subject());
            helper.setText(text, html);
            sender.send(message);
        } catch (MessagingException e) {
            throw new MailSendException("Could not build email " + mail.template(), e);
        }
    }

    private static ClassLoaderTemplateResolver resolver(TemplateMode mode, String suffix, int order) {
        var resolver = new ClassLoaderTemplateResolver();
        resolver.setPrefix("templates/mail/");
        resolver.setTemplateMode(mode);
        resolver.setCharacterEncoding(StandardCharsets.UTF_8.name());
        // Template names carry their extension ("invitation.txt"), which picks the mode.
        resolver.setResolvablePatterns(Set.of("*" + suffix));
        resolver.setCheckExistence(true);
        resolver.setOrder(order);
        return resolver;
    }
}
