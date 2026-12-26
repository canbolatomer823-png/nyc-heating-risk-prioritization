# AWS Deploy Folder

Bu klasör, `nyc-heat-risk` projesinin AWS/EKS dağıtım değerlerini tek yerden doldurmak için var.

## 0. Credential

Bu repo secrets tutmaz. AWS erişimini kendi makinede standart dosyalarla ver:

- `~/.aws/credentials`
- `~/.aws/config`

Örnek şablonlar:

- [aws-credentials.example](<project-root>/deploy/aws-credentials.example)
- [aws-config.example](<project-root>/deploy/aws-config.example)
- [AWS_CONSOLE_STEPS.md](<project-root>/deploy/AWS_CONSOLE_STEPS.md)

## 1. Env dosyasını oluştur

Örneği kopyala:

```bash
cp deploy/aws.env.example deploy/aws.env
```

Sonra şu alanları doldur:

- `AWS_REGION`
- `AWS_ACCOUNT_ID`
- `ARTIFACT_BUCKET`
- `ARTIFACT_PREFIX`
- `ECR_REPOSITORY`
- `EKS_CLUSTER_NAME`
- `IRSA_ROLE_ARN`
- `IMAGE_TAG`

Not:

- Repo içinde boş kalmaması için varsayılan bir [aws.env](<project-root>/deploy/aws.env) bıraktım.
- Bu dosyada `AWS_ACCOUNT_ID=000000000000` ve benzeri sentinel değerler var.
- Gerçek deploy öncesi bunları düzeltmen gerekir.

## 2. Önce doğrula

```bash
python3 src/aws/validate_deploy_env.py \
  --env-file deploy/aws.env
```

## 3. Render et

```bash
python3 src/aws/render_deployment_assets.py \
  --env-file deploy/aws.env \
  --project-root . \
  --output-dir deploy/rendered
```

## 4. Çıktılar

Render sonrası burada oluşur:

- `deploy/rendered/k8s/`
- `deploy/rendered/sql/04_athena_external_tables.sql`
- `deploy/rendered/deployment-summary.md`

Bu sayede placeholder’ları tek tek elle değiştirmek zorunda kalmazsın.

## 5. Tek komut

İstersen iki adımı birleştir:

```bash
bash deploy/prepare_deploy.sh
```

Her dizinden çalışacak kısa yol:

```bash
make -C <project-root> deploy-render
make -C <project-root> k8s-check
make -C <project-root> deploy-day-status
```

Alanların AWS’te nereden bulunacağını görmek için:

- [AWS_ENV_SETUP.md](<project-root>/deploy/AWS_ENV_SETUP.md)
- [AWS_VALUES_GUIDE.md](<project-root>/deploy/AWS_VALUES_GUIDE.md)
- [FINAL_AWS_CHECKLIST.md](<project-root>/deploy/FINAL_AWS_CHECKLIST.md)

Ek araçlar:

- `bash deploy/configure_aws_env.sh --account-id 123456789012`
- `python3 src/aws/preflight_check.py --env-file deploy/aws.env`
- `python3 src/aws/preflight_check.py --env-file deploy/aws.env --require-docker --require-kubectl`
- `python3 src/aws/render_tfvars.py --env-file deploy/aws.env`
- `python3 src/aws/bootstrap_stack.py --env-file deploy/aws.env --write-env`
- `python3 src/aws/ecr_login.py --env-file deploy/aws.env`
- `python3 src/aws/write_kubeconfig.py --env-file deploy/aws.env --output deploy/generated-kubeconfig.yaml`
- `bash deploy/run_local_smoke_test.sh`
- `bash deploy/check_k8s_manifests.sh`

Not:

- `projects/...` ile başlayan örnekler workspace kökünden çalıştırmak içindir.
- `make -C ...` örnekleri ise bulunduğun dizinden bağımsızdır.
## One-command release

Gercek AWS hesabinda env dosyasi doldurulduktan sonra tum publish/build/apply akisi tek komutta kosabilir:

```bash
make -C <project-root> release
```

Sadece komutlari gormek icin:

```bash
make -C <project-root> release-dry-run
```

Canli apply oncesi en sert yerel kontrol:

```bash
make -C <project-root> aws-preflight-release
```

Deploy gunu oncesi hizli hazirlik ozeti:

```bash
make -C <project-root> deploy-day-status
```

Bu komut:

- `aws.env` var mi bakar
- `~/.aws/credentials` ve `~/.aws/config` var mi bakar
- Docker daemon acik mi kontrol eder
- `kubectl` var mi bakar
- `aws.env` hala sentinel deger tasiyor mu kontrol eder
