单元测试
--------------

### 安装依赖
```
pip install pytest pytest-cov   
```

执行测试

```
pytest --cov=./ --cov-report=html
```

推荐在项目根目录使用 `make coverage`。它会使用隔离的测试运行时生成终端摘要和
`backend/htmlcov/index.html`，不会读写真实的 `config/`、`data/`。
