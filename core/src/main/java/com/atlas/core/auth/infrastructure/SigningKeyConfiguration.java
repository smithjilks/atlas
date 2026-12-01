package com.atlas.core.auth.infrastructure;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.jwk.RSAKey;
import java.io.IOException;
import java.security.KeyPairGenerator;
import java.security.NoSuchAlgorithmException;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.io.ResourceLoader;
import org.springframework.security.converter.RsaKeyConverters;

/**
 * The RSA key that signs access tokens. Its key id is the RFC 7638 thumbprint, so verifiers can
 * tell keys apart when one is rotated.
 */
@Configuration(proxyBeanMethods = false)
@EnableConfigurationProperties(AuthProperties.class)
class SigningKeyConfiguration {

    private static final Logger log = LoggerFactory.getLogger(SigningKeyConfiguration.class);
    private static final int GENERATED_KEY_BITS = 2048;

    @Bean
    RSAKey signingKey(AuthProperties properties, ResourceLoader resources)
            throws IOException, JOSEException, NoSuchAlgorithmException {
        RSAPublicKey publicKey;
        RSAPrivateKey privateKey;
        if (properties.hasConfiguredKeys()) {
            try (var in = resources.getResource(properties.publicKey()).getInputStream()) {
                publicKey = RsaKeyConverters.x509().convert(in);
            }
            try (var in = resources.getResource(properties.privateKey()).getInputStream()) {
                privateKey = RsaKeyConverters.pkcs8().convert(in);
            }
        } else {
            log.warn(
                    "No token signing key configured (atlas.auth.private-key / public-key); generated one for this run. "
                            + "Tokens stop working when core restarts. Configure a key outside development.");
            var generator = KeyPairGenerator.getInstance("RSA");
            generator.initialize(GENERATED_KEY_BITS);
            var pair = generator.generateKeyPair();
            publicKey = (RSAPublicKey) pair.getPublic();
            privateKey = (RSAPrivateKey) pair.getPrivate();
        }
        return new RSAKey.Builder(publicKey)
                .privateKey(privateKey)
                .keyIDFromThumbprint()
                .build();
    }
}
