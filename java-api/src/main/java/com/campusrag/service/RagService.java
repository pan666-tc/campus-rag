package com.campusrag.service;

import com.campusrag.dto.rag.RagQueryReq;
import com.campusrag.dto.rag.RagResponse;
import com.campusrag.exception.BusinessException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.time.Duration;

/**
 * Python RAG 服务的客户端：HTTP 调 /api/rag/query 与 /api/rag/query/stream
 * 相当于"把 Python 服务当外部数据源"，Java 端负责业务与鉴权
 */
@Service
public class RagService {

    private static final Logger log = LoggerFactory.getLogger(RagService.class);

    private final RestTemplate restTemplate;
    private final String baseUrl;
    private final ObjectMapper objectMapper;

    public RagService(RestTemplateBuilder builder,
                      ObjectMapper objectMapper,
                      @Value("${rag.python.base-url}") String baseUrl,
                      @Value("${rag.python.timeout-ms:120000}") int timeoutMs) {
        this.baseUrl = baseUrl;
        this.objectMapper = objectMapper;
        this.restTemplate = builder
                .requestFactory(() -> {
                    SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
                    factory.setConnectTimeout(Duration.ofSeconds(5));
                    factory.setReadTimeout(Duration.ofMillis(timeoutMs));
                    return factory;
                })
                .build();
    }

    /**
     * 调用 Python 的 /api/rag/query
     */
    public RagResponse query(String query, Integer topK, Double threshold) {
        RagQueryReq req = new RagQueryReq(query, topK, threshold);
        String url = baseUrl + "/api/rag/query";
        try {
            log.info("调用 Python RAG: {}", url);
            RagResponse resp = restTemplate.postForObject(url, req, RagResponse.class);
            if (resp == null) {
                throw new BusinessException(502, "Python RAG 服务返回为空");
            }
            return resp;
        } catch (RestClientException e) {
            log.error("调用 Python RAG 服务失败", e);
            throw new BusinessException(502, "Python RAG 服务不可用，请确认已启动 python-api（" + baseUrl + "）");
        }
    }

    /**
     * 流式调用 Python /api/rag/query/stream
     *
     * 边读边把 SSE 字节直接写给前端（透传，不缓存整段），同时把收到的内容累计下来，
     * 供上层解析 done 事件后落库。
     *
     * 用 Reader 而不是 byte[]：SSE 是 UTF-8 文本，按字节切块可能把中文截成半个字符。
     */
    public String streamQuery(String query, Integer topK, Double threshold, OutputStream out) {
        RagQueryReq req = new RagQueryReq(query, topK, threshold);
        String url = baseUrl + "/api/rag/query/stream";
        StringBuilder collected = new StringBuilder();
        try {
            log.info("流式调用 Python RAG: {}", url);
            restTemplate.execute(url, HttpMethod.POST,
                    request -> {
                        request.getHeaders().setContentType(MediaType.APPLICATION_JSON);
                        objectMapper.writeValue(request.getBody(), req);
                    },
                    response -> {
                        try (Reader reader = new InputStreamReader(response.getBody(), StandardCharsets.UTF_8)) {
                            char[] buf = new char[512];
                            int n;
                            while ((n = reader.read(buf)) != -1) {
                                String chunk = new String(buf, 0, n);
                                collected.append(chunk);
                                out.write(chunk.getBytes(StandardCharsets.UTF_8));
                                out.flush();
                            }
                        }
                        return null;
                    });
        } catch (RestClientException e) {
            // 前端主动断开（关页面、切会话）时，RestTemplate 会把底层 IOException 包成 RestClientException
            if (isClientAbort(e)) {
                log.warn("流式转发中断（前端已断开）：{}", e.getMessage());
                return collected.toString();
            }
            log.error("流式调用 Python RAG 服务失败", e);
            throw new BusinessException(502, "Python RAG 服务不可用，请确认已启动 python-api（" + baseUrl + "）");
        }
        return collected.toString();
    }

    /** 判断是否为前端断开导致的写失败，避免误报成"Python 服务不可用" */
    private boolean isClientAbort(Throwable e) {
        Throwable t = e;
        while (t != null) {
            if (t instanceof java.io.IOException) {
                return true;
            }
            t = t.getCause();
        }
        return false;
    }
}
